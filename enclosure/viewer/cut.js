const ink='#172e43'
const car='#596d7b'
const teal='#09796e'
const gold='#a65015'
const red='#bd4052'
const fmt=v=>Number(v.toFixed(3))
const xy=(x,z)=>fmt(x)+' '+fmt(-z)
function path(d,color,w=.48,fill='none',more=''){
    return '<path d="'+d+'" fill="'+fill+'" fill-rule="evenodd" stroke="'+color+'" stroke-width="'+w+'" stroke-linejoin="round" stroke-linecap="round" '+more+'/>'
}
const point=(x,z,r=1,c=ink)=>'<circle cx="'+x+'" cy="'+(-z)+'" r="'+r+'" fill="'+c+'"/>'
function label(x,z,t,c=ink,a='start',size=4.35,weight=550){
    return '<text x="'+x+'" y="'+(-z)+'" font-family="Inter,system-ui,sans-serif" fill="'+c+'" font-weight="'+weight+'" font-size="'+size+'" text-anchor="'+a+'">'+t+'</text>'
}
function line(points,col,attr='',w=.35){
    return path('M'+points.map(p=>xy(...p)).join('L'),col,w,'none',attr)
}
function curve(data,closed=true){
    return data.map(shape=>'M'+shape.map(p=>xy(-p[0],p[1])).join('L')+(closed?'Z':'')).join('')
}
function pointer(x,z,nx,nz,tx,text,clr=ink,size=4.2){
    return line([[x,z],[nx,nz],[tx,nz]],clr,'',.4)+point(x,z,.86,clr)+label(tx,nz+1.65,text,clr,tx>nx?'end':'start',size)
}
function diagram(q,station='P',zoom=false,compare=true,back=false){
    const [edge,rim,slope]=back?[-23.35,15,Math.tan(Math.PI/60)]:[-23.3,15.5,0]
    const onRim=z=>edge+(z-rim)*slope
    const collisions=back?{P:[-.71,-.29],E:[-2.09,-1.63],D:[-.60,-3.26],T:[-3.22,-1.99]}:{P:[-.44,.45],E:[-2.24,-.83],D:[-.96,-1.34],T:[-3.34,-1.22]}
    const compareName=back?'Straight lead':'Straight drop'
    const power=station==='P',foot=['D','T','E'].includes(station)
    const scale=zoom?.47:1
    const view=zoom?[-49,-27,96,71]:[-101,-111,204,164]
    const [x0,z0,w,h]=view
    const bg='<rect x="'+x0+'" y="'+z0+'" width="'+w+'" height="'+h+'" fill="#f9fbfa"/>'
    let grid='',face='',anno='',surf='',overlay=''
    for(const x of Array.from({length:21},(_,i)=>10*i-100))grid+=line([[x,125],[x,-65]],'#d9e3e5','',.18*scale)
    for(const z of Array.from({length:19},(_,i)=>10*i-60))grid+=line([[-115,z],[115,z]],'#d9e3e5','',.18*scale)
    grid+=line([[-110,0],[110,0]],'#869eab','stroke-dasharray="1.3 1.3"',.32*scale)
    for(const [k,section] of Object.entries(q)){
        if(k==='dash'||k==='camera'){
            surf+=path(curve(section,false),car,(zoom?.62:.98))
            continue
        }
        if(k==='Pixels')continue
        if(k==='Vertical'||k.startsWith('Flat_')){
            if(compare&&((power&&k==='Vertical')||(foot&&k.startsWith('Flat_')))){
                overlay+=path(curve(section),red,.52*scale,'#bd405213','stroke-dasharray="'+(1.45*scale)+' '+(.88*scale)+'"')
            }
            continue
        }
        if(back&&station==='C'&&compare&&(k==='Housing'||k==='Lens')){
            overlay+=path(curve(section),red,.55*scale,'none','transform="translate(-3.102 0)" stroke-dasharray="'+(1.45*scale)+' '+(.88*scale)+'"')
        }
        const key=k.split('_')[0]
        const [edge,fill]=({Housing:[ink,'#2c4051'],Lens:['#327f9d','#57acc0'],Frame:['#617583','#8c9fac'],Shoe:['#086c64','#20988c'],Liner:['#39745d','#aece8a'],Straight:['#b45512','#ec8830'],Drop:['#b45512','#f5a03f'],Pi4B:['#297456','#3b946b'],LCD:['#317b76','#499394']})[key]||['#8b9daa','#bdc9cc']
        face+=path(curve(section),edge,.27*scale,fill)
    }
    if(!zoom){
        anno+=label(-95,101,'← Driver',car,'start',4.2)+label(96,101,'Windshield →',car,'end',4.2)
        anno+=line([[onRim(12),12],[onRim(97),97]],'#207b8b','stroke-dasharray="1.4 1.4"',.52)
        if(back)anno+=line([[edge,rim],[edge,97]],'#809ba8','stroke-dasharray="1.4 1.4"',.48)
        anno+=pointer(onRim(78)+.96,78,-43,85,-83,back?'3°  ·  Leaned back':'0°  ·  Upright',ink,4.7)
        const cost=p=>Math.hypot(p[0]+10,p[1]-86)
        const shell=q.Housing.flat().sort((a,b)=>cost(a)-cost(b))[0]
        anno+=pointer(-shell[0],shell[1],35,72,85,'Display case',ink)
        anno+=label(-92,45,'Camera housing',car,'start',4.1)
        anno+=label(62,25,'Dash',car)
        anno+=pointer(edge,rim,-52,-18,-92,'Rim +'+rim+' mm',teal,4.1)
        if(power){
            anno+=pointer(-6.8,-12,16,-19,64,'Offset lead',gold)
            if(compare)anno+=pointer(...collisions.P,23,-31,78,compareName,red)
        }else if(foot){
            anno+=pointer(-13,-10,13,-17,67,'Contoured riser',teal)
            if(compare)anno+=pointer(...collisions[station],25,-29,77,'Flat foot',red)
        }else{
            const dist=p=>Math.hypot(p[0]-11,p[1]+20)
            const curvePoint=q.camera.flat().sort((a,b)=>dist(a)-dist(b))[0]
            anno+=pointer(-curvePoint[0],curvePoint[1],19,-26,75,'Curved shroud',car)
        }
        anno+=label(-92,-47,'10 mm grid',car,'start',3.55,480)
        anno+=label(95,-47,'Center lip at 0 mm',car,'end',3.55,480)
    }else{
        anno+=label(-46,23,'← Driver',car,'start',2.15)+label(46,23,'Windshield →',car,'end',2.15)
        anno+=label(30,5,'Dash lip',car,'start',2.45)
        anno+=label(-46,-35,'Shroud',car,'start',2.45)
        if(power){
            anno+=pointer(-5.7,-4,7,-11,40,'5.5 mm offset',gold,2.5)
            if(compare)anno+=pointer(...collisions.P,13,-5,39,compareName,red,2.45)
            anno+=pointer(back?-7.367:-7.1,-17,12,-24,40,'End of model',gold,2.4)
        }else if(foot){
            anno+=pointer(-13.5,-9,1,-14,39,'Contoured riser',teal,2.5)
            anno+=pointer(-13.4,station==='T'?-28.5:-25,4,-32,39,'2 mm liner',teal,2.5)
            if(compare)anno+=pointer(...collisions[station],12,-6,39,'Flat foot',red,2.4)
        }else{
            anno+=pointer(-21,-11,2,-16,36,'Steep curve',car,2.45)
            if(back){
                anno+=pointer(compare?-26.04:-24.46,compare?11.84:11.62,-30,6,-46,compare?'Contact':'3.1 mm gap',compare?red:teal,2.35)
                anno+=pointer(-22.18,18.16,-30,15,-46,'Glass',teal,2.35)
            }else{
                anno+=pointer(onRim(rim+.6),rim+.6,-30,9,-46,'Rim',teal,2.45)
            }
        }
        anno+=label(44,-40,'Grid spacing 10 mm',car,'end',2.05,500)
    }
    return {view:view.join(' '),html:bg+grid+face+surf+overlay+anno}
}
export {diagram}
