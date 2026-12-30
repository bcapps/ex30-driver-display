const fs = require('node:fs')
const {deflateSync} = require('node:zlib')
const root = require('node:path').resolve(__dirname,'../..')
const scan = process.argv.includes('--scan')
const modules = root + '/viewer/node_modules'
const out = __dirname+'/..'
const read = file => fs.readFileSync(file, 'utf8')
const json = file => JSON.parse(read(file))
const encode = file => deflateSync(fs.readFileSync(file)).toString('base64')
// A UI-only rebuild can reuse the embedded meshes from the checked-in viewer.
let saved
function packed(id, file) {
  if(fs.existsSync(file)) return encode(file)
  saved ??= read(out+'/EX30-fit.html')
  if(saved.includes('2024 Ultra fit surfaces')) {
    const data = saved.match(new RegExp('<script id="'+id+'" type="text/plain">([^<]+)</script>'))
    if(data) return data[1]
  }
  throw new Error('Rebuild mesh '+file+' before packaging the viewer')
}
const {default_layout:primary,comparisons} = json(root+'/checks/verification.json').viewer
const keys = [primary,...comparisons].sort((a,b)=>Number(a)-Number(b))
const map = load => Object.fromEntries(keys.map(k=>[k,load(k)]))
function measures(k) {
  const {gaps:g,travel,rim_z:z,points,stations,back_deg,mounts} = json(out+'/check-'+k+'.json')
  const setback = 76.242*Math.sin(back_deg*Math.PI/180)
  const variants = {original:{gaps:g,travel},...mounts}
  for(const [name,{gaps,travel:t}] of Object.entries(variants)) {
    const id = name==='original' ? k : k+'-'+name
    const parts = Object.keys(gaps).filter(p=>!['Lens','Rigid','Straight_plug','Drop_lead'].includes(p))
    const wheel = Math.min(...parts.map(part=>gaps[part].wheel))
    variants[name]={id,parts,wheel,down:t.down,in:t.toward_windshield,both:t.diagonal}
  }
  return {z,setback,points,stations,variants,glass:g.Lens.sensor,body:g.Rigid.dash,
    lead:g.Drop_lead.dash,gap:g.Rigid.sensor}
}
const models=map(measures)
const assemblies=keys.flatMap(k=>Object.values(models[k].variants).map(v=>v.id))
const sections=map(k=>{
  const cuts=json('cuts'+k+'.json')
  for(const [station,parts] of Object.entries(json('mounts'+k+'.json'))) Object.assign(cuts[station],parts)
  return cuts
})
const profiles=json('visibility.json')
const frames=Object.fromEntries(fs.readdirSync(root+'/viewer/frames').filter(f=>f.endsWith('.png')).map(f=>[f.slice(0,-4),'data:image/png;base64,'+fs.readFileSync(root+'/viewer/frames/'+f,'base64')]))
const bundle=require(modules+'/esbuild').buildSync({
  entryPoints:['study.js'],bundle:true,minify:true,write:false,format:'iife',
  nodePaths:[modules],banner:{js:'/*\n'+read(modules+'/three/LICENSE')+'\n*/'}
}).outputFiles[0].text
const data={
  __REFERENCE__:scan?'scan':'fit surfaces',
  __DEFAULT__:primary,
  __ANGLES__:keys.map(k=>`<option value="${k}"${k===primary?' selected':''}>Tilt ${k}°</option>`).join('\n'),
  __MESHES__:keys.map(k=>`<script id="model-${k}" type="text/plain">${packed('model-'+k,'web'+k+'.glb')}</script>`).join('\n'),
  __STEPS__:assemblies.map(id=>'<script id="step-'+id+'" type="text/plain">'+encode(out+'/EX30-'+id+'.step')+'</script>').join('\n'),
  __PDF__:fs.readFileSync(out+'/EX30-cardboard.pdf','base64'),
  __CAR__:scan ? encode(root+'/build/vehicle.glb') : packed('car',root+'/build/fit-surfaces.glb'),
  __DATA__:JSON.stringify({models,frames,sections,profiles}),
  __SCRIPT__:bundle.replace(/<\/script/gi,'<\\/script')
}
const html=read('study.html').replace(/__[A-Z]+__/g,m=>data[m])
const file=out+(scan?'/EX30-scan-fit.html':'/EX30-fit.html')
fs.writeFileSync(file,html)
console.log(file)
module.exports = assemblies
