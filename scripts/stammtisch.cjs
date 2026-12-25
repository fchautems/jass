const fs=require('fs'),vm=require('vm'),readline=require('readline');
// Les binaires et les scripts du jeu restent externes au dépôt.
const hashes={
 'worker.js':'25378B660E8967C3C4367A3BE642D786D00818EC679E699AFB19E8A28B9F18F1',
 'jass.js':'B230F1F60B927FA63DA547A8212FD31B7BE353CBBA45BB634749D66A9B408BC8',
 'jass.wasm':'FA42C74DC408494F4154D095B347AE0BBF4172E33C415D88C0CB07C9585D6FFB',
 'models/card_policy_strong.bin':'6191668205046DBF9501CE1DA53E3FF001C4FA737DC3880DE73A78894C23A7DD',
 'models/card_policy.bin':'B2187C0A7D3424CD5E64EE2AD579E8A1F65FACF4DB148F819132221B5BF0180B',
 'models/trump_policy.bin':'5F7E228BDE52D7E0D8151F0DA58F43AED22C27FFE41829ECA0115A25ED066318'
};
function file(name) {
 const data=fs.readFileSync(name);
 if(require('crypto').createHash('sha256').update(data).digest('hex').toUpperCase()!==hashes[name])
   throw Error('Version non vérifiée de '+name);
 return data;
}
const bins=Object.fromEntries(['trump_policy','card_policy','card_policy_strong'].map(n=>['models/'+n+'.bin',file('models/'+n+'.bin')]));
const config={instantiateWasm:(imports,cb)=>{let m=new WebAssembly.Module(config.wasmBinary);let instance=new WebAssembly.Instance(m,imports);cb(instance,m);return instance.exports},wasmBinary:file('jass.wasm'),printErr:console.error};
const ctx=vm.createContext({performance,console,TextDecoder,TextEncoder,URL, setTimeout,clearTimeout,config,importScripts:()=>{},postMessage:()=>{},fetch:async n=>new Response(bins[n]||config.wasmBinary,{headers:{'Content-Type':'application/wasm'}})});
vm.runInContext(file('jass.js').toString()+';const createModule=createJassModule;createJassModule=()=>createModule(config);',ctx);
vm.runInContext(file('worker.js').toString()+';globalThis.api={init,handlers,observe,bitsOf}',ctx);
(async()=>{const {init,handlers,observe,bitsOf}=ctx.api;await init();
for await(const line of readline.createInterface({input:process.stdin})){
 const [cmd,n,team]=JSON.parse(line);let o;
 if(cmd==='start'){o=await handlers.newGame({seed:n,rules:1,seats:[team,team+2]});o.dealt=observe().hands.map(m=>bitsOf(m))}
 else if(cmd==='bot')o=await handlers.bot({spec:n});
 else o=await handlers.play({action:n});
 console.log(JSON.stringify([o.toMove,o.legal,o.action,o.finalScore,o.dealt,o.trump,o.nPlayed]))
}})().catch(e=>{console.error(e);process.exitCode=1})
