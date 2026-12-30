const fs = require('node:fs')
const {deflateSync} = require('node:zlib')
const root = require('node:path').resolve(__dirname,'../..')
const site = process.argv.includes('--site')
const scan = site || process.argv.includes('--scan')
const dist = root+'/build/site'
if(site)fs.mkdirSync(dist,{recursive:true})
const modules = root + '/viewer/node_modules'
const out = __dirname+'/..'
const read = file => fs.readFileSync(file, 'utf8')
const json = file => JSON.parse(read(file))
// UI-only rebuilds can reuse the meshes embedded in the offline viewer.
let saved
function packed(id,file) {
  if(fs.existsSync(file)) return deflateSync(fs.readFileSync(file))
  if(id==='car' && scan)throw new Error('Run source/vehicle.py with the registered scan first')
  saved ??= read(out+'/EX30-fit.html')
  if(saved.includes('2024 Ultra fit surfaces')) {
    const data = saved.match(new RegExp('<script id="'+id+'" type="text/plain">([^<]+)</script>'))
    if(data) return Buffer.from(data[1],'base64')
  }
  throw new Error('Rebuild '+file+' before packaging the viewer')
}
function asset(id,file) {
  const bytes=packed(id,file)
  if(site){
    fs.writeFileSync(dist+'/'+id+'.bin',bytes)
    return ''
  }
  return '<script id="'+id+'" type="text/plain">'+bytes.toString('base64')+'</script>'
}
const {default_layout:primary} = json(root+'/checks/verification.json').viewer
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
const fit=measures(primary)
const assemblies=Object.values(fit.variants).map(v=>v.id)
const sections=json('cuts'+primary+'.json')
for(const [station,parts] of Object.entries(json('mounts'+primary+'.json'))) Object.assign(sections[station],parts)
const profiles=json('visibility.json')[primary]
const frames=Object.fromEntries(fs.readdirSync(root+'/viewer/frames').filter(f=>f.endsWith('.png')).map(f=>[f.slice(0,-4),'data:image/png;base64,'+fs.readFileSync(root+'/viewer/frames/'+f,'base64')]))
const bundle=require(modules+'/esbuild').buildSync({
  entryPoints:['study.js'],bundle:true,minify:true,write:false,format:'iife',
  nodePaths:[modules],banner:{js:'/*\n'+read(modules+'/three/LICENSE')+'\n*/'}
}).outputFiles[0].text
const data={
  __REFERENCE__:scan?'scan':'fit surfaces',
  __DEFAULT__:primary,
  __BADGE__:read(root+'/viewer/EX30.svg').trim(),
  __REGULAR__:fs.readFileSync(root+'/../display/fonts/VolvoNovum-Regular.ttf','base64'),
  __MEDIUM__:fs.readFileSync(root+'/../display/fonts/VolvoNovum-Medium.ttf','base64'),
  __ASSETS__:[
    asset('car',root+(scan?'/build/vehicle.glb':'/build/fit-surfaces.glb')),
    asset('model','web'+primary+'.glb'),
    ...assemblies.map(id=>asset('step-'+id,out+'/EX30-'+id+'.step'))
  ].join('\n'),
  __PDF__:fs.readFileSync(out+'/EX30-cardboard.pdf','base64'),
  __DATA__:JSON.stringify({fit,frames,sections,profiles}),
  __SCRIPT__:bundle.replace(/<\/script/gi,'<\\/script')
}
const html=read('study.html').replace(/__[A-Z]+__/g,m=>data[m])
const file=site?dist+'/index.html':out+(scan?'/EX30-scan-fit.html':'/EX30-fit.html')
fs.writeFileSync(file,html)
console.log(file)
module.exports = assemblies
