"""Optional portability checks. Run with wgpu 0.33 and NumPy in a test environment.

Checks a complete quadratic proposal score and just the uncongested speed
step in motion.h. No production dependencies or personal race data.
"""
from statistics import median
from time import perf_counter

import numpy as np
import wgpu

KERNEL = """
@group(0) @binding(0) var<storage, read> rows: array<u32>;
@group(0) @binding(1) var<storage, read> coefficient: array<i32>;
@group(0) @binding(2) var<storage, read> state: array<vec4<f32>>;
@group(0) @binding(3) var<storage, read_write> result: array<vec4<i32>>;
var<workgroup> rounded: array<f32,64>;
@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    let n = gid.x;
    var sum = 0i;
    for (var i = 0u; i < 16u; i++) {
        let a = rows[16u*n+i];
        sum += coefficient[a*64u+a];
        for (var j = 0u; j < i; j++) {
            sum += coefficient[a*64u+rows[16u*n+j]];
        }
    }
    let s = state[n];
    let proposed = s.x + s.y*s.z;
    let speed = select(max(proposed,s.w),min(proposed,s.w),s.x <= s.w);
    // Keep the multiplication separated by a visible rounding point.
    // Shuffle the slot at the barrier to avoid a local load/store fold.
    let lane = n % 64u;
    rounded[lane] = s.y*s.z;
    workgroupBarrier();
    let m = n ^ 1u;
    let t = state[m];
    let staged = t.x + rounded[lane ^ 1u];
    let split = select(max(staged,t.w),min(staged,t.w),t.x <= t.w);
    result[n] = vec4<i32>(sum,bitcast<i32>(speed),bitcast<i32>(split),0);
}
"""


def benchmark(adapter,rows,coeff,state,expected,speed):
    device = adapter.request_device_sync()
    try:
        module = device.create_shader_module(code=KERNEL)
        pipe = device.create_compute_pipeline(layout='auto',compute={'module':module,'entry_point':'main'})
        buffers = [device.create_buffer_with_data(data=x,usage=wgpu.BufferUsage.STORAGE)
                   for x in (rows,coeff,state)]
        out = device.create_buffer(size=len(rows)*16,usage=wgpu.BufferUsage.STORAGE|wgpu.BufferUsage.COPY_SRC)
        bindings = device.create_bind_group(layout=pipe.get_bind_group_layout(0),
                    entries=[{'binding':i,'resource':{'buffer':b,'size':b.size}}
                             for i,b in enumerate([*buffers,out])])
        times = []
        for _ in range(10):
            start = perf_counter()
            command = device.create_command_encoder()
            work = command.begin_compute_pass()
            work.set_pipeline(pipe)
            work.set_bind_group(0,bindings)
            work.dispatch_workgroups(len(rows)//64)
            work.end()
            device.queue.submit([command.finish()])
            result = np.frombuffer(device.queue.read_buffer(out),np.int32).reshape(-1,4)
            times.append(1000*(perf_counter()-start))
            if not np.array_equal(result[:,0],expected):
                raise AssertionError('Quadratic proposal mismatch')
        differences = np.count_nonzero(result[:,1]!=speed.view(np.int32))
        split = np.count_nonzero(result[:,2]!=speed.view(np.int32)[np.arange(len(rows))^1])
        print(adapter.summary,'scores OK, speed mismatches',differences,
              'after barrier',split,'median dispatch + readback',round(median(times[1:]),3),'ms')
        return split
    finally:
        device.destroy()


if __name__=='__main__':
    rng = np.random.default_rng(2407)
    n = 65536
    rows = rng.random((n,64),dtype=np.float32).argsort(axis=1)[:,:16].astype(np.uint32)
    coeff = rng.integers(-5000,5001,size=(64,64),dtype=np.int32)
    coeff = coeff+coeff.T
    state = rng.uniform([12,-1,1/60,13],[23,3,1/10,24],size=(n,4)).astype(np.float32)
    current,accel,dt,target = state.T
    proposed = current + accel*dt
    speed = np.where(current<=target,np.minimum(proposed,target),np.maximum(proposed,target))
    start = perf_counter()
    expected = sum(coeff[rows[:,i],rows[:,j]] for i in range(16) for j in range(i+1))
    print(n,'builds, NumPy score reference',round(1000*(perf_counter()-start),2),'ms')
    devices = [a for a in wgpu.gpu.enumerate_adapters_sync()
               if a.info['backend_type'] in ('Vulkan','D3D12') and a.info['adapter_type']!='CPU']
    if not devices:
        raise SystemExit('No Vulkan or D3D12 adapter found')
    results = [benchmark(a,rows,coeff,state,expected,speed) for a in devices]
    if any(results):
        raise SystemExit('Split arithmetic diverged from the reference')
