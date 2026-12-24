import {execFileSync} from 'node:child_process';
import {existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {delimiter, dirname, join, resolve} from 'node:path';

const npm=process.env.npm_execpath;
const windows=process.platform==='win32';
const bin=windows?'Scripts':'bin';
const nodePackage='node-'+(windows?'win':process.platform)+'-'+process.arch;
const runtime=resolve('.cache/check-node/node_modules',nodePackage,'bin');
const pythonBin=resolve('.cache/check-env',bin);
const node=join(runtime,windows?'node.exe':'node');
const python=join(pythonBin,windows?'python.exe':'python');
const read=path=>readFileSync(path,'utf8').trim();
const git=(...args)=>execFileSync('git',args,{encoding:'utf8'}).trim();
function run(command,args,options={}){
  execFileSync(command,args,{stdio:'inherit',windowsHide:true,...options});
}

function install(){
  // Leave existing user and organization hooks intact.
  const hook=git('rev-parse','--git-path','hooks/pre-push');
  const body=read('scripts/pre-push').replaceAll('\r\n','\n')+'\n';
  const localHooks=join(git('rev-parse','--git-common-dir'),'hooks');
  const version=read('.node-version');
  if(process.versions.node!==version&&(!existsSync(node)||execFileSync(node,['-p','process.versions.node'],{encoding:'utf8'}).trim()!==version)){
    run(process.execPath,[npm,'install','--prefix','.cache/check-node','--no-save','--ignore-scripts','--no-audit','--no-fund',
      nodePackage+'@'+version]);
  }
  const base=process.env.UMALYTICS_CHECK_PYTHON||'python';
  const current=execFileSync(base,['-c','import platform;print(platform.python_version())'],{encoding:'utf8'}).trim();
  if(current!==read('.python-version'))throw Error('Set UMALYTICS_CHECK_PYTHON to Python '+read('.python-version')+' before setup.');
  const config=resolve('.cache/check-env/pyvenv.cfg');
  if(!existsSync(python)||!existsSync(config)||!read(config).split(/\r?\n/).includes('version = '+current)){
    run(base,['-m','venv','.cache/check-env']);
  }
  run(python,['-m','pip','install','--only-binary=:all:','-r','scripts/requirements-checks.txt']);
  if(resolve(dirname(hook))!==resolve(localHooks))throw Error('Custom hooks path. Chain scripts/pre-push from your existing hook.');
  if(existsSync(hook)&&read(hook)!==body.trim())throw Error('Existing pre-push hook preserved. Chain scripts/pre-push from it.');
  mkdirSync(localHooks,{recursive:true});
  if(!existsSync(hook))writeFileSync(hook,body,{flag:'wx',mode:0o755});
  console.log('Release preflight enabled for pushes to master.');
}

function check(ref){
  if(ref!=='HEAD'&&ref!=='--staged'&&!/^([a-f0-9]{40}|[a-f0-9]{64})$/.test(ref))throw Error('Expected a commit ID or --staged.');
  const tree=ref==='--staged'?git('write-tree'):git('rev-parse','--verify',ref+'^{tree}');
  // Keep any caller-specific index in the source repository.
  delete process.env.GIT_INDEX_FILE;
  const folder=mkdtempSync(join(tmpdir(),'umalytics-check-'));
  try{
    // A private index, dependencies and build outputs. Neither untracked files
    // nor another worktree's installed workers can affect the outgoing tree.
    run('git',['clone','--shared','--quiet','--no-checkout','--',process.cwd(),folder]);
    const cwd={cwd:folder};
    run('git',['read-tree',tree],cwd);
    run('git',['-c','core.autocrlf=false','checkout-index','--all'],cwd);
    const expected=read(join(folder,'.node-version'));
    const executable=process.versions.node===expected?process.execPath:node;
    if(!existsSync(executable)||!existsSync(python))throw Error('Run npm run checks:install to prepare the pinned runtimes.');
    const env={...process.env};
    const pathKey=Object.keys(env).find(k=>k.toUpperCase()==='PATH');
    env[pathKey]=[dirname(executable),pythonBin,env[pathKey]].join(delimiter);
    env.UMALYTICS_CHECK_PYTHON=python;
    env.npm_execpath=npm;
    console.log('Checking release tree',tree);
    run(executable,[npm,'ci','--prefer-offline','--no-audit','--no-fund'],{cwd:folder,env});
    run(executable,['scripts/check-release.mjs','--group','preflight','--staged'],{cwd:folder,env});
  }finally{
    rmSync(folder,{recursive:true,force:true,maxRetries:5,retryDelay:200});
  }
}

try{
  if(!npm)throw Error('Use npm run check:push or npm run checks:install.');
  if(process.argv[2]==='--install')install();
  else check(process.argv[2]??'HEAD');
}catch(error){
  console.error('Release preflight failed:',error.message);
  process.exitCode=1;
}
