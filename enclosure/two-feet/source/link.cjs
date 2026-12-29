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
const keys = ['3','8','10','10-high']
const map = load => Object.fromEntries(keys.map(k=>[k,load(k)]))
function measures(k) {
  if(k==='3') return {glass:4.703,body:3.057,lead:3.052,gap:3.071,z:15,down:4.2725,in:3.9637,both:2.18675}
  const {gaps:g,travel:t,rim_z:z} = json(out+'/check-'+k+'.json')
  return {z,glass:g.Lens.sensor,body:g.Rigid.dash,lead:g.Drop_lead.dash,gap:g.Rigid.sensor,down:t.down,in:t.toward_windshield,both:t.diagonal}
}
const visibility=json('visibility.json')
const frames=Object.fromEntries(fs.readdirSync(root+'/viewer/frames').filter(f=>f.endsWith('.png')).map(f=>[f.slice(0,-4),'data:image/png;base64,'+fs.readFileSync(root+'/viewer/frames/'+f,'base64')]))
const bundle=require(modules+'/esbuild').buildSync({
  entryPoints:['study.js'],bundle:true,minify:true,write:false,format:'iife',
  nodePaths:[modules],banner:{js:'/*\n'+read(modules+'/three/LICENSE')+'\n*/'}
}).outputFiles[0].text
const data={
  __REFERENCE__:scan?'scan':'fit surfaces',
  __BASE__:encode(root+'/viewer/assets/3deg.glb'),__EIGHT__:packed('eight','web8.glb'),
  __TEN__:packed('ten','web10.glb'),__HIGH__:packed('high','web10-high.glb'),
  __CAR__:scan ? encode(root+'/build/vehicle.glb') : packed('car',root+'/build/fit-surfaces.glb'),
  __DATA__:JSON.stringify({models:map(measures),frames,sections:map(k=>json('cuts'+k+'.json')),profiles:map(k=>visibility[k]['0'])}),
  __SCRIPT__:bundle.replace(/<\/script/gi,'<\\/script')
}
const html=read('study.html').replace(/__[A-Z]+__/g,m=>data[m])
const file=out+(scan?'/EX30-scan-fit.html':'/EX30-fit.html')
fs.writeFileSync(file,html)
console.log(file)
