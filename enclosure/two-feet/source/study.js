import * as T from 'three'
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'

const el=id=>document.getElementById(id)
const text=(id,value)=>el(id).textContent=value
const {sections,models:data,frames,profiles}=JSON.parse(el('data').textContent)
const labels={park:'Park',night:'Drive · Night',day:'Drive · Day',drive:'Drive',ready:'Ready',trip:'Trip',welcome:'Welcome',metric:'Metric',charging:'Charging','charge-fault':'Charging fault',msg:'Message'}
const textures={}
for(const [k,name] of Object.entries(labels)) el('frame').add(new Option(name,k))
let surface,flat=false
const layers=['dash','wheel','sensor']
const stage=el('stage')
const colors={Housing:'#344859',Shoe:'#1b9b91',Extended:'#1b9b91',Cradle:'#1b9b91',Side:'#a8ce86',Liner:'#a8ce86',Straight:'#df7824',Drop:'#f39838',Lens:'#559db1',Pi4B:'#298661',LCD:'#499c96',Frame:'#8396a4'}
const modes={
  section:['C',[365,84,65],[0,34,13],201,139,'Driver on left'],
  gap:['C',[129,11,19],[0,10,24],66,45,'Case to camera cover'],
  foot:['E',[318,71,35],[46.5,16,15],159,128,'Right foot'],
  power:['P',[255,13,15],[21.4,4,11],100,58,'Power lead'],
  corner:['T',[230,4,8],[0,4,8],77,42,'Case to dash'],
  front:['C',[146,186,397],[0,37,20],298,202,'Assembly'],
  driver:['C',[0,340.6,650],[0,51,22],323,191,'Driver']
}
let mode='driver',mount='original',angle=el('angles').value,cam,control,scene,renderer,car,models,ready=false,caps,queued=false
const variant=()=>data[angle].variants[mount]
const mountParts=new Set(Object.values(data[angle].variants).flatMap(v=>v.parts))
const included=name=>!mountParts.has(name)||variant().parts.includes(name)
const mountView=()=>mode==='foot'&&!el('cut').checked
const preset=()=>mountView()?['E',[77,124,-230],[0,0,31],260,133]:modes[mode]
const backPlane=new T.Plane(new T.Vector3(1,0,0),0)
const station=()=>data[angle].stations[modes[mode][0]]
const plane=new T.Plane(new T.Vector3(-1,0,0),0)
const list=value=>[...el(value).querySelectorAll('button')]
function select(){
    for(const b of list('mounts'))b.setAttribute('aria-pressed',b.dataset.mount===mount)
    for(const b of list('views'))b.setAttribute('aria-pressed',b.dataset.mode===mode)
    const m=data[angle]
    text('mountGap',variant().wheel.toFixed(2)+' mm')
    text('top',m.setback.toFixed(2)+' mm')
    for(const key of ['z','gap','glass','body','lead'])text(key,m[key].toFixed(2)+' mm')
    el('heightControl').hidden=mode!=='driver'
    el('spreadControl').hidden=flat||!mountView()
    el('step').href='EX30-'+variant().id+'.step'
    el('frame').hidden=!['driver','front'].includes(mode)
}
function showScreen(){
    const k=el('frame').value
    if(flat){
        const image=new Image()
        const view=el('flat').querySelector('canvas').getContext('2d')
        image.onload=()=>{
            if(el('frame').value!==k||!flat)return
            const [t,b]=profiles[angle][el('height').value]
            const ctx=view
            function shade(points,edge){
                ctx.beginPath()
                ctx.moveTo(0,edge)
                points.forEach((row,i)=>ctx.lineTo(i*1280/(points.length-1),row))
                ctx.lineTo(1280,edge)
                ctx.closePath()
                ctx.fill()
            }
            view.drawImage(image,0,0)
            view.fillStyle='#384652'
            shade(t,0)
            shade(b,400)
        }
        image.src=frames[k]
    }else if(ready){
        if(!textures[k]){
            const map=new T.TextureLoader().load(frames[k],paint)
            map.colorSpace=T.SRGBColorSpace
            map.flipY=false
            map.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy())
            textures[k]=map
        }
        surface.map=textures[k]
        surface.needsUpdate=true
        paint()
    }
}
const line=points=>points.map(([x,z],i)=>(i?'L':'M')+(-x)+','+(-z)).join(' ')
function illustration(){
    const key=modes[mode][0]
    let faces=''
    for(const [name,paths] of Object.entries(sections[angle][key])){
        if(name==='Pixels'||!included(name))continue
        const skin=name==='camera'||name==='dash'
        const edge=skin?'#465969':'#254251'
        const fill=skin?'none':(colors[name.split('_')[0]]||'#b8c9ce')
        faces+='<path d="'+paths.map(line).join(' ')+'" stroke="'+edge+'" stroke-width="'+(skin?.75:.17)+'" fill="'+fill+'" fill-rule="evenodd"/>'
    }
    el('diagram').setAttribute('viewBox',mode==='gap'?'-42 -23 36 26':mode==='corner'?'-48 -23 72 45':mode==='power'?'-52 -32 96 61':'-84 -102 165 146')
    el('diagram').innerHTML=faces
}
function paint(){
    if(!ready||queued)return
    queued=true
    requestAnimationFrame(()=>{
        queued=false
        renderer.render(scene,cam)
    })
}
function resize(){
    if(!ready)return
    const w=stage.clientWidth,h=stage.clientHeight
    if(!w||!h)return
    renderer.setSize(w,h,false)
    const [,p,t,width,height]=preset()
    cam.aspect=w/h
    const d=Math.hypot(...p.map((v,i)=>v-t[i]))
    cam.fov=T.MathUtils.radToDeg(2*Math.atan(Math.max(height,width/cam.aspect)/(2*d)))
    cam.updateProjectionMatrix()
    paint()
}
function shift(){
    const axis=el('axis').value,amount=+el('amount').value
    const both=axis==='both'
    const reach=variant()[axis]
    const units=both?' mm per axis':' mm'
    text('shiftLabel',both?'Each direction':'Shift')
    text('movement',amount.toFixed(1)+' mm')
    text('shiftNote','First contact with the dash at '+reach.toFixed(2)+units)
    el('shiftNote').style.color=amount>=reach?'#ad382d':''
    if(!ready)return
    const dy=axis==='in'?0:-amount
    const dz=axis==='in'||both?-amount:0
    for(const m of [models[angle],caps.children[0],caps.children[1]])m.position.set(0,dy,dz)
    for(const key of ['sensor','wheel'])car.getObjectByName(key).position.set(0,dy/1000,dz/1000)
    let info=el('cut').checked?modes[mode][5]:''
    const marker=caps.getObjectByName('measure')
    if(marker){
        marker.visible=!amount&&el('dash').checked
        const label=mode==='corner'?'Case':'Cable'
        const distance=mode==='corner'?data[angle].body:data[angle].lead
        info=marker.visible&&el('cut').checked?label+' to dash · '+distance.toFixed(2)+' mm':''
    }
    text('status',amount?el('axis').selectedOptions[0].text+' · '+amount.toFixed(1)+units:info)
    paint()
}
function capSlice(){
    if(caps){
        scene.remove(caps)
        caps.traverse(obj=>{obj.geometry?.dispose()
                             obj.material?.dispose()})
    }
    caps=new T.Group()
    const moving=new T.Group()
    const cover=new T.Group()
    caps.add(moving,cover)
    scene.add(caps)
    const key=modes[mode][0]
    const x=station()
    plane.constant=x+.025
    backPlane.constant=3-x
    for(const [name,loops] of Object.entries(sections[angle][key])){
        if(name==='Pixels'||!included(name))continue
        for(const loop of loops){
            const scanned=name==='dash'||name==='camera'
            let part
            if(scanned){
                const points=loop.map(([z,y])=>new T.Vector3(x-.27,y,z))
                const curve=new T.CurvePath()
                for(let i=1;i<points.length;i++)curve.add(new T.LineCurve3(points[i-1],points[i]))
                part=new T.Mesh(new T.TubeGeometry(curve,Math.max(8,points.length*3),.19,10,false),new T.MeshBasicMaterial({color:0x536b77}))
            }else{
                const shape=new T.Shape(loop.map(([z,y])=>new T.Vector2(-z,y)))
                const geo=new T.ShapeGeometry(shape)
                geo.rotateY(Math.PI/2)
                geo.translate(x+.014,0,0)
                const c=colors[name.split('_')[0]]||'#b1bfc6'
                part=new T.Mesh(geo,new T.MeshBasicMaterial({color:c,side:T.DoubleSide}))
            }
            part.name=name
            if(name==='dash')caps.add(part)
            else if(name==='camera')cover.add(part)
            else moving.add(part)
        }
    }
    if(mode==='corner'||mode==='power'){
        const pts=data[angle].points[mode==='corner'?'Rigid':'Drop_lead']
        const [a,b]=pts.map(([z,,y])=>new T.Vector3(x-.5,y,z))
        const shape=new T.TubeGeometry(new T.LineCurve3(a,b),2,.17,8,false)
        const ink=new T.MeshBasicMaterial({color:0xcd3356,depthTest:false,depthWrite:false})
        const mark=new T.Mesh(shape,ink)
        mark.name='measure'
        mark.renderOrder=4
        for(const pt of [a,b]){
            const dot=new T.Mesh(new T.SphereGeometry(.39,16,12),ink)
            dot.position.copy(pt)
            dot.renderOrder=4
            mark.add(dot)
        }
        caps.add(mark)
    }
}
function showMount(){
    const isolated=mountView()
    const spread=isolated?Number(el('spread').value)/100:0
    const open=Math.max(0,(spread-.35)/.65)
    for(const obj of models[angle].children){
        const name=obj.name
        const sideHardware=/^(Bolt|Nut)_[LR]$/.test(name)
        obj.visible=included(name)&&(!isolated||mountParts.has(name)||sideHardware)
        if(!obj.visible)continue
        const sign=name.endsWith('_L')?-1:1
        // Positions are local to the GLB, which uses meters.
        let dx=0,dy=0
        if(name==='Bolt_center')dy=34*spread
        else if(name==='Nut_center')dy=6*open
        else if(sideHardware||mountParts.has(name)){
            dx=sign*24*spread
            dy=10*open
            if(name.startsWith('Side_pad_'))dx=sign*12*spread
            if(name.startsWith('Liner_'))dx=dy=0
            if(name.startsWith('Nut_'))dy+=12*spread
            if(name.startsWith('Bolt_'))dx+=sign*20*spread
        }
        obj.position.set(dx/1000,dy/1000,0)
    }
    paint()
}
function refresh(){
    select()
    if(flat){
        const driver=mode==='driver'
        el('diagram').toggleAttribute('hidden',driver)
        el('flat').hidden=!driver
        text('status',driver?'Screen visibility · 2D':'Cross section · 2D')
        if(driver)showScreen()
        else illustration()
        return
    }
    if(!ready)return
    const cut=el('cut').checked
    for(const [a,o] of Object.entries(models))o.visible=a===angle
    showMount()
    for(const key of layers)car.getObjectByName(key).visible=el(key).checked
    renderer.clippingPlanes=cut?(['corner','power'].includes(mode)?[plane,backPlane]:[plane]):[]
    caps.visible=cut
    caps.traverse(obj=>{
        if(obj.name==='camera')obj.visible=el('sensor').checked
        if(obj.name==='dash')obj.visible=el('dash').checked
    })
    shift()
}
function choose(name){
    mode=name
    el('wheel').checked=name==='driver'
    el('cut').checked=!['front','driver','foot'].includes(name)
    el('dash').checked=name!=='foot'
    el('sensor').checked=true
    frameView()
}
function frameView(){
    if(ready){
        const [,p,t]=preset()
        if(mode==='corner'){
            t[0]=station()
            p[0]=t[0]+230
        }
        cam.position.set(...p)
        control.target.set(...t)
        control.update()
        capSlice()
        resize()
    }
    refresh()
}
async function unpack(id){
    const raw=el(id).textContent.trim()
    const packet=typeof Uint8Array.fromBase64==='function'?Uint8Array.fromBase64(raw):Uint8Array.from(atob(raw),c=>c.charCodeAt(0))
    return new Response(new Blob([packet]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer()
}
// Local STEP links can open as plain text. Save the exact selected assembly as a file.
el('step').onclick=async event=>{
    if(!window.DecompressionStream)return
    event.preventDefault()
    const id=variant().id
    const file=new Blob([await unpack('step-'+id)],{type:'application/octet-stream'})
    const link=document.createElement('a')
    link.href=URL.createObjectURL(file)
    link.download='EX30-'+id+'.step'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),30000)
}
async function read(id){
    const model=(await new GLTFLoader().parseAsync(await unpack(id),'')).scene
    model.scale.setScalar(1000)
    return model
}
async function init(){
    const canvas=document.createElement('canvas')
    const context=canvas.getContext('webgl2',{antialias:true,alpha:true})
    if(!context)return fallback()
    renderer=new T.WebGLRenderer({canvas,context,antialias:true,alpha:true})
    canvas.addEventListener('webglcontextlost',fallback)
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2))
    canvas.setAttribute('aria-label','EX30 fit study with rotatable display, camera housing and dashboard')
    scene=new T.Scene()
    cam=new T.PerspectiveCamera(24,1,.8,4000)
    control=new OrbitControls(cam,canvas)
    control.minDistance=12
    control.maxDistance=2100
    control.zoomToCursor=true
    control.addEventListener('change',paint)
    scene.add(new T.HemisphereLight(0xf8fbff,0xd2dbe5,1.7))
    for(const [x,y,z,w] of [[420,500,370,1.85],[-420,230,120,1.1],[60,360,-440,1.9],[0,-300,55,.55]]){
        const m=new T.DirectionalLight(0xffffff,w)
        m.position.set(x,y,z)
        scene.add(m)
    }
    const keys=Object.keys(data)
    const [vehicle,...parts]=await Promise.all(['car',...keys.map(k=>'model-'+k)].map(read))
    models=Object.fromEntries(keys.map((k,i)=>[k,parts[i]]))
    car=vehicle
    surface=new T.MeshBasicMaterial({side:T.DoubleSide,polygonOffset:true,polygonOffsetUnits:-3})
    for(const m of Object.values(models))m.getObjectByName('Pixels').material=surface
    scene.add(car,...parts)
    stage.insertBefore(canvas,el('status'))
    ready=true
    showScreen()
    new ResizeObserver(resize).observe(stage)
    choose(mode)
}
function fallback(){
    flat=true
    ready=false
    if(renderer)renderer.domElement.hidden=true
    el('toggles').hidden=true
    el('axis').closest('.panel').hidden=true
    el('views').querySelector('[data-mode="front"]').hidden=true
    choose(mode==='front'?'driver':mode)
}
for(const b of list('mounts'))b.onclick=()=>{
    mount=b.dataset.mount
    if(ready)capSlice()
    refresh()
}
el('spread').oninput=()=>{if(ready)showMount()}
el('angles').onchange=()=>{
    const old=station()
    angle=el('angles').value
    if(ready&&mode==='corner'&&old!==station()){
        const dx=station()-old
        cam.position.x+=dx
        control.target.x+=dx
        control.update()
    }
    if(ready)capSlice()
    refresh()
}
for(const b of list('views'))b.onclick=()=>choose(b.dataset.mode)
for(const k of layers)el(k).onchange=refresh
el('cut').onchange=()=>mode==='foot'?frameView():refresh()
function updateHeight(){
    const change=Number(el('height').value)
    text('heightValue',(change>0?'+':'')+change+' mm')
    modes.driver[1][1]=340.6+change
    if(mode!=='driver')return
    if(flat)return showScreen()
    if(!ready)return
    cam.position.set(...modes.driver[1])
    control.target.set(...modes.driver[2])
    control.update()
    resize()
}
el('height').oninput=updateHeight
el('height').value=0
el('reset').onclick=()=>{
    el('spread').value=0
    el('height').value=0
    updateHeight()
    el('amount').value=0
    choose(mode)
}
el('axis').onchange=()=>{
    el('amount').value=0
    shift()
}
el('amount').oninput=shift
el('frame').onchange=showScreen
el('details').ontoggle=()=>{
    el('info').hidden=!el('details').open
    if(el('info').hidden){
        el('amount').value=0
        shift()
    }
}
el('details').open=false
el('spread').value=0
el('amount').value=0
el('frame').value='park'
choose('driver')
init().catch(error=>{
    console.error(error)
    fallback()
})
