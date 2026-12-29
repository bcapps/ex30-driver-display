import * as T from 'three'
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'
import {diagram} from './cut.js'

const el=id=>document.getElementById(id)
const {profiles,masks,pics,frames,backProfiles,backPics}=JSON.parse(el('DATA').textContent)
const text=(id,val)=>el(id).textContent=val
const list=id=>[...el(id).querySelectorAll('button[data-id]')]
function select(id,value){
    for(const b of list(id))b.setAttribute('aria-pressed',String(b.dataset.id===String(value)))
}
function buttons(id,fn){
    for(const b of list(id))b.onclick=()=>fn(b.dataset.id)
}
function mode(id){
    select('tabs',id)
    for(const b of list('tabs'))el(b.dataset.id).hidden=b.dataset.id!==id
    el('six').hidden=id!=='sight'
    if(tilt===6&&id!=='sight')angle(back?3:0)
    if(id==='model') resize()
}
buttons('tabs',mode)
document.querySelector('[data-go]').onclick=()=>{
    zoom=true
    el('compare').checked=false
    section('C')
    mode('side')
}
const labels={night:'Drive · Night',day:'Drive · Day',drive:'Drive',park:'Park',ready:'Ready',trip:'Trip',welcome:'Welcome',metric:'Metric',charging:'Charging','charge-fault':'Charging fault',msg:'Message'}
for(const id of ['frame','example']){
    for(const [k,name] of Object.entries(labels))el(id).add(new Option(name,k))
    el(id).onchange=()=>setScreen(el(id).value)
}
let frame='night',station='C',zoom=true,back=true
function setScreen(key){
    frame=key
    el('frame').value=el('example').value=key
    el('frameimg').src=frames[key]
    el('frameimg').alt=labels[key]+' screen'
    if(pixels){
        if(!tex[key]){
            const t=new T.TextureLoader().load(frames[key],draw)
            t.colorSpace=T.SRGBColorSpace
            t.flipY=false
            t.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy())
            tex[key]=t
        }
        pixels.map=tex[key]
        pixels.needsUpdate=true
        draw()
    }
    vision()
}
const cuts={
    P:['21.4 mm right','A short bend clears the lip',
       'The port points down. A vertical 3.5 mm lead intersects the dash. Two gentle arcs move it toward the driver, then turn it straight down again.',
       [['Toward driver','5.5 mm'],['Bend radius','12.5 mm'],['Lead to dash','3.0 mm'],['Lead to shroud','7.0 mm']],
       'The modeled lead stops above the shroud. It starts to bend 14.5 mm below the socket. The actual cable and route beyond this point need checking.'],
    C:['Centerline','The glass is vertical',
       'The blue dashed line follows the rim. The lower edge clears the camera housing with the glass upright. The gray curves trace the scan.',
       [['Screen angle','0°'],['Rim above datum','15.5 mm'],['Case to shroud','3.3 mm'],['Drop over 15 mm','14.6 mm']],
       'This slice passes between the feet. The two supports sit 46.5 mm to either side.'],
    T:['58 mm right','The closest case corner',
       'The right socket comes closest to the dashboard here. The scan curves toward the case at the outside edge of the support.',
       [['Case to dash','3.35 mm'],['Right riser to dash','3.71 mm'],['Liner thickness','2 mm']],
       'Distances are the shortest 3D gaps across each part. A single section can look more generous.']
}
for(const [code,side,drop,gap] of [['D','left','11.33','5.69'],['E','right','11.32','3.71']]){
    cuts[code]=['46.5 mm '+side,'A curved seat on the '+side,
        'The ' + side + ' support follows its own patch of the shroud. A flat foot would extend into the edge of the dash.',
        [['Drop over 15 mm',drop+' mm'],['Riser to dash',gap+' mm'],['Liner thickness','2 mm']],
        'The green liner follows the scan surface. This models contact only. It does not establish attachment strength.']
}
const leaned=structuredClone(cuts)
leaned.C[1]='Where the case clears the cover'
leaned.C[2]='The curved feet touch through their liners, 46.5 mm to either side of this cut. The lower case stays clear of the camera cover to allow for fit error.'
leaned.C[3]=[['Case to shroud','3.07 mm'],['Glass to shroud','4.70 mm'],['Case to dash','3.06 mm'],['Top setback','4.0 mm']]
leaned.C[4]='The dashed comparison moves the case 3.10 mm toward you. First contact is about 4 mm left of center. Dash clearance grows to 5.06 mm. This would need new feet.'
leaned.P[2]='An unbent lead coming straight out of the port touches the lip. The modeled cable bends toward the driver and finishes vertically.'
leaned.P[3][1][1]='10 mm'
leaned.P[3][2][1]='3.05 mm'
leaned.P[3][3][1]='6.79 mm'
leaned.D[3][1][1]='5.83 mm'
leaned.E[3][1][1]='4.05 mm'
leaned.T[3][0][1]='3.06 mm'
leaned.T[3][1][1]='4.05 mm'
function section(code){
    station=code
    select('stations',code)
    const [where,title,body,stats,note]=(back?leaned:cuts)[code]
    text('atCut',where)
    text('cutTitle',title)
    text('cutExplain',body)
    text('cutNote',note)
    el('cutStats').innerHTML='<dl class="stats">'+stats.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+v+'</dd></div>').join('')+'</dl>'
    el('comparebox').hidden=code==='C'&&!back
    text('cname',code==='C'?'Compare first contact':code==='P'?'Compare straight lead':'Compare flat foot')
    text('zoom',zoom?'Full height':'Zoom to lip')
    el('zoom').setAttribute('aria-pressed',String(zoom))
    const {view,html}=diagram((back?backProfiles:profiles)[code],code,zoom,el('compare').checked,back)
    el('profile').setAttribute('viewBox',view)
    el('profile').innerHTML=html
}
buttons('stations',section)
el('compare').onchange=()=>section(station)
el('zoom').onclick=()=>{
    zoom=!zoom
    section(station)
}
el('svgSave').onclick=()=>{
    const v=el('profile').cloneNode(true)
    const [,,w,h]=v.getAttribute('viewBox').split(' ').map(Number)
    v.removeAttribute('id')
    v.setAttribute('width','1400')
    v.setAttribute('height',Math.round(1400*h/w))
    const data=new Blob([new XMLSerializer().serializeToString(v)],{type:'image/svg+xml'})
    const a=document.createElement('a')
    a.href=URL.createObjectURL(data)
    a.download='EX30-'+(back?'3deg-back-':'upright-')+station+(zoom?'-detail':'')+'.svg'
    document.body.append(a)
    a.click()
    a.remove()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}

let tilt=3,eye=0
const heights=masks.heights.filter(Number.isInteger)
const shade=(path,y)=>'<path stroke="#ffd398" stroke-width="1.5" fill="url(#hatch)" d="M-1 '+y+' L-1 '+path[0][1]+' L'+path.map(p=>p.join(' ')).join(' L')+' L1281 '+path[path.length-1][1]+' L1281 '+y+'Z"/>'
function vision(){
    const dz=heights[el('height').value]
    const test=masks.tests.find(({pos})=>pos[0]===tilt&&pos[1]===dz&&pos[2]===eye)
    select('ang',tilt)
    select('eyes',eye)
    const key=masks.frames.indexOf(frame)
    const count=test.count[key]
    const bad=test.count.filter(n=>n>0).length
    text('tiltlabel',tilt===6?'6° back · preview':(tilt?'3° back':'Upright · 0°'))
    text('zOut',dz===0?'Reference':Math.abs(dz)+' mm '+(dz>0?'up':'down'))
    el('height').setAttribute('aria-valuetext',el('zOut').textContent)
    text('yOut',eye===0?'Center':Math.abs(eye)+' mm '+(eye>0?'right':'left'))
    text('visionTitle',count?'An edge is clipped':'Content is visible')
    const msg=count?count.toLocaleString()+' content pixels hidden':'Only background is hidden'
    const other=bad?bad+' of '+test.count.length+' screens lose some content at this viewpoint.':'All '+test.count.length+' screens keep their content in view at this angle and eye position.'
    el('status').innerHTML='<b>'+msg+'</b>'+other
    el('status').classList.toggle('warn',bad>0)
    el('mask').innerHTML='<defs><pattern id="hatch" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(37)"><rect width="14" height="14" fill="#9a581c" fill-opacity=".53"/><path d="M0 0V14" stroke="#ffc477" stroke-width="5"/></pattern></defs>'+shade(test.top,-3)+shade(test.bottom,403)
}
function angle(value){
    tilt=value
    if(tilt!==6)back=tilt===3
    const shifted=tilt===0?'Top and bottom are vertically aligned.':tilt===3?'The top sits 4.0 mm closer to the windshield than the bottom.':'The top sits 8.0 mm closer to the windshield. Visibility preview only.'
    text('shift',shifted)
    text('pitchTitle',back?'Leaning back 3°':'Upright at 0°')
    text('pitchText',back?'The two feet meet the shroud through 2 mm liners. The lower rim clears the curved cover while the glass sits slightly farther away.':'The glass sits vertically behind the camera housing. This position gives the case a little more room and the cable a gentler bend.')
    text('rise',back?'15.0 mm':'15.5 mm')
    text('offset',back?'23.35 mm':'23.3 mm')
    text('cGap',back?'3.07 mm':'3.31 mm')
    text('dGap',back?'3.06 mm':'3.35 mm')
    el('fallback').src=(back?backPics:pics)[current]
    showLayers()
    section(station)
    vision()
}
buttons('ang',v=>angle(Number(v)))
buttons('eyes',v=>{eye=Number(v)
    vision()
})
el('height').oninput=vision
el('clearEye').onclick=()=>{
    el('height').value=4
    eye=0
    angle(3)
}

// Three coordinates are lateral position, height and distance toward the driver.
const poses={
    drive:[[0,340.6,650],[0,55,22],334,'Reference eye','The rim and camera housing cover some of the margins. Use Sightlines to see what happens at other eye heights.'],
    assembly:[[-171,157,315],[0,38,11],286,'Wheel hidden','The housing keeps the original panel and Pi in place. Both versions use the same side locks.'],
    back:[[117,146,-294],[0,33,5],284,'From the windshield','The rear sits just above the lip. Select Supports to see the contact surfaces with the dash removed.'],
    shoes:[[58,32,-207],[0,0,19],173,'Dash and wheel hidden','Teal marks the two individual risers. The short orange lead stops above the shroud. The bend is easier to see in the cable section.'],
    park:[[0,340.6,650],[0,51,22],268,'Reference eye · zoomed','Look at the top corners in this view. Try moving the eye up 20 mm in Sightlines to see the effect on Park.']
}
const stage=el('stage'),tex={}
const layers=['wheel','dash','sensor','parts']
let current='drive', renderer, scene, camera, controls, car, alternative, pixels, fallback=false, pending=false
function draw(){
    if(!car||pending||fallback||el('model').hidden)return
    pending=true
    requestAnimationFrame(()=>{
        pending=false
        if(!fallback)renderer.render(scene,camera)
    })
}
function resize(){
    const w=stage.clientWidth,h=stage.clientHeight
    if(!w||!h||!car||fallback)return
    const [p,t,width]=poses[current]
    const d=Math.hypot(...p.map((v,i)=>v-t[i]))
    renderer.setSize(w,h,false)
    camera.aspect=w/h
    camera.fov=T.MathUtils.radToDeg(2*Math.atan(width/(2*d*Math.min(1.92,camera.aspect))))
    camera.updateProjectionMatrix()
    draw()
}
function showLayers(){
    if(!car||fallback)return
    car.traverse(obj=>{
        if(!obj.isMesh)return
        const group=obj.userData.group
        obj.visible=layers.includes(group)?el(group).checked:!back&&el('parts').checked
    })
    alternative.visible=back&&el('parts').checked
    const hidden=layers.filter(k=>!el(k).checked).map(k=>({sensor:'shroud',parts:'display'})[k]||k)
    text('viewInfo',hidden.length?'Hidden · '+hidden.join(', '):poses[current][3])
    draw()
}
function view(name){
    current=name
    select('views',name)
    const [p,t,,,note]=poses[name]
    el('fallback').src=(back?backPics:pics)[name]
    el('fallback').alt=poses[name][3]+' · '+note
    text('viewNote',note)
    if(!car||fallback)return
    el('wheel').checked=name==='drive'||name==='park'
    el('dash').checked=name!=='shoes'
    el('sensor').checked=el('parts').checked=true
    camera.position.set(...p)
    controls.target.set(...t)
    controls.update()
    resize()
    showLayers()
    setScreen(name==='park'?'park':'night')
}
function stills(){
    fallback=true
    el('layers').hidden=el('reset').hidden=true
    el('fallback').hidden=false
    if(renderer)renderer.domElement.hidden=true
    text('dragmessage',el('CAR').textContent?'Choose a viewpoint above. Orbit needs WebGL 2.':'Choose a rendered view. Rebuild with the local scan for 3D orbit.')
    text('viewInfo','Rendered scan')
    view(current)
}
async function unpack(key){
    const str=el(key).textContent.trim()
    const packed=typeof Uint8Array.fromBase64==='function'?Uint8Array.fromBase64(str):Uint8Array.from(atob(str),c=>c.charCodeAt(0))
    const bytes=await new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer()
    const gltf=await new GLTFLoader().parseAsync(bytes,'')
    gltf.scene.scale.setScalar(1000)
    return gltf.scene
}
async function load(){
    if(!el('CAR').textContent)return stills()
    const canvas=document.createElement('canvas')
    const context=canvas.getContext('webgl2',{antialias:true,alpha:true})
    if(!context)return stills()
    renderer=new T.WebGLRenderer({canvas,context,alpha:true,antialias:true})
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2))
    canvas.addEventListener('webglcontextlost',stills)
    canvas.setAttribute('aria-label','Rotatable display and scanned vehicle geometry')
    scene=new T.Scene()
    scene.add(new T.HemisphereLight(0xf8fbff,0xc7d5e3,1.52))
    for(const [x,y,z,w] of [[-360,520,385,1.6],[320,140,110,.77],[40,340,-440,1.62],[0,-320,-80,.36]]){
        const light=new T.DirectionalLight(0xffffff,w)
        light.position.set(x,y,z)
        scene.add(light)
    }
    camera=new T.PerspectiveCamera(24,1,8,4000)
    controls=new OrbitControls(camera,canvas)
    controls.minDistance=28
    controls.maxDistance=1520
    controls.zoomToCursor=true
    controls.addEventListener('change',draw)
    const [upright,leanedBack,vehicle]=await Promise.all(['GLB','EXTRA','CAR'].map(unpack))
    if(fallback)return
    car=upright
    alternative=leanedBack
    car.add(...vehicle.children)
    scene.add(car,alternative)
    pixels=new T.MeshBasicMaterial({toneMapped:false,side:T.FrontSide,polygonOffset:true,polygonOffsetFactor:0,polygonOffsetUnits:-3})
    for(const model of [car,alternative])model.getObjectByName('Pixels').material=pixels
    stage.insertBefore(canvas,el('viewInfo'))
    el('fallback').hidden=true
    el('layers').hidden=el('reset').hidden=false
    text('dragmessage','Drag to orbit · Scroll to zoom · Right-drag to pan')
    new ResizeObserver(resize).observe(stage)
    view(current)
}
buttons('views',view)
for(const k of layers)el(k).onchange=showLayers
el('reset').onclick=()=>view(current)
el('layers').hidden=el('reset').hidden=true
text('dragmessage','Preparing 3D view…')
mode('model')
angle(3)
setScreen('park')
view('drive')
load().catch(e=>{
    console.error('3D initialization failed',e)
    stills()
})
