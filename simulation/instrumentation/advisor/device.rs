//! Optional driver API. The CPU worker still works without an NVIDIA driver.
use crate::checkout_state::*;
use std::{ffi::c_void, mem::size_of, ptr::null_mut};
type Handle = *mut c_void;
type Status = i32;
#[link(name = "kernel32")]
extern "system" {
    fn LoadLibraryExW(file: *const u16, handle: Handle, flags: u32) -> Handle;
    fn GetProcAddress(module: Handle, name: *const u8) -> Handle;
    fn FreeLibrary(module: Handle) -> i32;
}
struct Library(Handle);
impl Drop for Library {
    fn drop(&mut self) {
        unsafe {
            FreeLibrary(self.0);
        }
    }
}
macro_rules! functions{
    ($($name:ident($($arg:ty),*)),*)=>{
        #[allow(non_snake_case)]
        struct Api{
            _library: Library,
            $($name:unsafe extern "system" fn($($arg),*)->Status,)*
        }
        impl Api{
            unsafe fn load()->Option<Self>{
                let name:Vec<_>="nvcuda.dll\0".encode_utf16().collect();
                let module=LoadLibraryExW(name.as_ptr(),null_mut(),0x800);
                if module.is_null(){return None;}
                let lib=Library(module);
                Some(Self{
                    $($name:{
                        let ptr=GetProcAddress(module,concat!(stringify!($name),"\0").as_ptr());
                        if ptr.is_null(){return None;}
                        std::mem::transmute::<Handle,unsafe extern "system" fn($($arg),*)->Status>(ptr)
                    },)*
                    _library:lib
                })
            }
        }
    }
}
functions!(
    cuInit(u32),
    cuDeviceGet(*mut i32, i32),
    cuDeviceGetCount(*mut i32),
    cuDeviceGetAttribute(*mut i32, i32, i32),
    cuCtxCreate_v2(*mut Handle, u32, i32),
    cuCtxDestroy_v2(Handle),
    cuModuleLoadData(*mut Handle, *const c_void),
    cuModuleGetFunction(*mut Handle, Handle, *const u8),
    cuMemAlloc_v2(*mut u64, usize),
    cuMemFree_v2(u64),
    cuMemAllocHost_v2(*mut Handle, usize),
    cuMemFreeHost(Handle),
    cuMemcpyHtoDAsync_v2(u64, *const c_void, usize, Handle),
    cuStreamCreate(*mut Handle, u32),
    cuStreamQuery(Handle),
    cuStreamSynchronize(Handle),
    cuCtxSynchronize(),
    cuEventCreate(*mut Handle, u32),
    cuEventRecord(Handle, Handle),
    cuEventSynchronize(Handle),
    cuMemcpyHtoD_v2(u64, *const c_void, usize),
    cuMemcpyDtoH_v2(*mut c_void, u64, usize),
    cuLaunchKernel(Handle, u32, u32, u32, u32, u32, u32, u32, Handle, *mut Handle, *mut Handle)
);
const MAX_STREAMS: usize = 6;
const LOAD: usize = 128;
pub(super) struct Device {
    streams: [Handle; MAX_STREAMS],
    events: [Handle; 4],
    buffer: Handle,
    sent: usize,
    api: Api,
    context: Handle,
    kernel: Handle,
    twelve: Handle,
    track: u64,
    src: u64,
    dst: u64,
    capacity: usize,
}
impl Drop for Device {
    fn drop(&mut self) {
        unsafe {
            (self.api.cuCtxSynchronize)();
            if !self.buffer.is_null() {
                (self.api.cuMemFreeHost)(self.buffer);
            }
            (self.api.cuCtxDestroy_v2)(self.context);
        }
    }
}
fn ok(value: Status) -> Option<()> {
    (value == 0).then_some(())
}
impl Device {
    pub(super) fn open() -> Option<Self> {
        if std::env::var_os("UMALYTICS_ADVISOR_CPU").is_some() {
            return None;
        }
        unsafe {
            let api = Api::load()?;
            ok((api.cuInit)(0))?;
            let mut count = 0;
            ok((api.cuDeviceGetCount)(&mut count))?;
            for ordinal in 0..count {
                let mut id = 0;
                ok((api.cuDeviceGet)(&mut id, ordinal))?;
                let attribute = |a: i32| {
                    let mut out = 0;
                    ok((api.cuDeviceGetAttribute)(&mut out, a, id)).map(|_| out)
                };
                let arch = 10 * attribute(75)? + attribute(76)?;
                if arch < 86 {
                    continue;
                }
                let mut context = null_mut();
                if (api.cuCtxCreate_v2)(&mut context, 4, id) != 0 {
                    continue;
                }
                let mut d = Device {
                    api,
                    context,
                    streams: [null_mut(); MAX_STREAMS],
                    events: [null_mut(); 4],
                    buffer: null_mut(),
                    sent: 0,
                    kernel: null_mut(),
                    twelve: null_mut(),
                    track: 0,
                    src: 0,
                    dst: 0,
                    capacity: 0,
                };
                let mut image = null_mut();
                let bytes = include_bytes!(concat!(env!("OUT_DIR"), "/launch.fatbin"));
                ok((d.api.cuModuleLoadData)(&mut image, bytes.as_ptr().cast()))?;
                ok((d.api.cuModuleGetFunction)(
                    &mut d.kernel,
                    image,
                    b"run_nine\0".as_ptr(),
                ))?;
                ok((d.api.cuModuleGetFunction)(
                    &mut d.twelve,
                    image,
                    b"run_twelve\0".as_ptr(),
                ))?;
                ok((d.api.cuMemAlloc_v2)(
                    &mut d.track,
                    MAX_LAYOUTS * size_of::<Track>(),
                ))?;
                for s in &mut d.streams {
                    ok((d.api.cuStreamCreate)(s, 1))?;
                }
                for event in &mut d.events {
                    ok((d.api.cuEventCreate)(event, 2))?;
                }
                ok((d.api.cuMemAllocHost_v2)(
                    &mut d.buffer,
                    4 * LOAD * size_of::<Start>(),
                ))?;
                return Some(d);
            }
            None
        }
    }
    pub(super) fn prepare(&mut self, n: usize) -> Option<()> {
        if n == 0 || n > 32768 {
            return None;
        }
        let api = &self.api;
        unsafe {
            if self.capacity < n {
                self.capacity = 0;
                if self.src != 0 {
                    ok((api.cuMemFree_v2)(self.src))?;
                    self.src = 0;
                }
                if self.dst != 0 {
                    ok((api.cuMemFree_v2)(self.dst))?;
                    self.dst = 0;
                }
                ok((api.cuMemAlloc_v2)(&mut self.src, n * size_of::<Start>()))?;
                ok((api.cuMemAlloc_v2)(&mut self.dst, n * size_of::<Outcome>()))?;
                self.capacity = n;
            }
        }
        Some(())
    }
    pub(super) fn load(&mut self, offset: usize, batch: &[Start], slot: usize) -> Option<()> {
        if offset + batch.len() > self.capacity || batch.len() > LOAD || slot >= MAX_STREAMS {
            return None;
        }
        let buf = self.sent % 4;
        let stream = self.streams[slot];
        unsafe {
            if self.sent >= 4 {
                ok((self.api.cuEventSynchronize)(self.events[buf]))?;
            }
            let dst = self.buffer.cast::<Start>().add(buf * LOAD);
            std::ptr::copy_nonoverlapping(batch.as_ptr(), dst, batch.len());
            ok((self.api.cuMemcpyHtoDAsync_v2)(
                self.src + (offset * size_of::<Start>()) as u64,
                dst.cast(),
                std::mem::size_of_val(batch),
                stream,
            ))?;
            ok((self.api.cuEventRecord)(self.events[buf], stream))?;
            self.sent += 1;
            Some(())
        }
    }
    pub(super) fn load_track(&mut self, t: &Track, index: usize) -> Option<()> {
        if index >= MAX_LAYOUTS {
            return None;
        }
        // Pageable sources can be staged internally by the driver. Wait
        // for each layout once before launching a stream that reads it.
        unsafe {
            ok((self.api.cuMemcpyHtoD_v2)(
                self.track + (index * size_of::<Track>()) as u64,
                (t as *const Track).cast(),
                size_of::<Track>(),
            ))?;
        }
        Some(())
    }
    pub(super) fn launch(
        &mut self,
        twelve: bool,
        first: usize,
        n: usize,
        slot: usize,
    ) -> Option<()> {
        if first + n > self.capacity || slot >= MAX_STREAMS {
            return None;
        }
        let api = &self.api;
        unsafe {
            let mut arg = n as u32;
            let mut from = self.src + (first * size_of::<Start>()) as u64;
            let mut to = self.dst + (first * size_of::<Outcome>()) as u64;
            let mut args = [
                (&mut self.track as *mut u64).cast(),
                (&mut from as *mut u64).cast(),
                (&mut to as *mut u64).cast(),
                (&mut arg as *mut u32).cast(),
            ];
            ok((api.cuStreamSynchronize)(null_mut()))?;
            let stream = self.streams[slot];
            ok((api.cuLaunchKernel)(
                if twelve { self.twelve } else { self.kernel },
                (arg + 63) / 64,
                1,
                1,
                64,
                1,
                1,
                0,
                stream,
                args.as_mut_ptr(),
                null_mut(),
            ))?;
            (api.cuStreamQuery)(stream);
        }
        Some(())
    }
    pub(super) fn finish(&self, n: usize) -> Option<Vec<Outcome>> {
        if n > self.capacity {
            return None;
        }
        let api = &self.api;
        unsafe {
            ok((api.cuCtxSynchronize)())?;
            let mut out = Vec::<Outcome>::with_capacity(n);
            ok((api.cuMemcpyDtoH_v2)(
                out.as_mut_ptr().cast(),
                self.dst,
                n * size_of::<Outcome>(),
            ))?;
            out.set_len(n);
            Some(out)
        }
    }
}
