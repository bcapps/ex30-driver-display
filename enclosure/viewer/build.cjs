const fs = require('node:fs')
const {deflateSync} = require('node:zlib')
const {buildSync} = require('esbuild')
const read = path => fs.readFileSync(path, 'utf8')
const json = path => JSON.parse(read(path))
const png = path => 'data:image/png;base64,' + fs.readFileSync(path + '.png', 'base64')
const pack = path => deflateSync(fs.readFileSync(path)).toString('base64')
const table = (keys, load) => Object.fromEntries(keys.map(key => [key, load(key)]))
const views = angle => table(['drive','assembly','back','shoes','park'], key => png('views/' + angle + '/' + key))
const masks = json('assets/masks.json')
const data = {
    profiles: json('assets/upright.json'),
    backProfiles: json('assets/3deg.json'),
    masks, pics: views('upright'), backPics: views('3deg'),
    frames: table(masks.frames, key => png('frames/' + key))
}

const js = buildSync({
    entryPoints: ['viewer.js'], bundle: true, minify: true, legalComments: 'inline',
    format: 'iife', write: false,
    banner: {js:'/*\n' + read('node_modules/three/LICENSE') + '\n*/'}
}).outputFiles[0].text
const withCar = process.argv.includes('--scan')
const codes = {
    ...json('guidance.json'),
    JS_INJECT: js.replace(/<\/script/gi,'<\\/script'),
    DATA_INJECT: JSON.stringify(data),
    GLB_INJECT: withCar ? pack('assets/upright.glb') : '',
    EXTRA_INJECT: withCar ? pack('assets/3deg.glb') : '',
    CAR_INJECT: withCar ? pack('../build/vehicle.glb') : ''
}
const html = read('viewer.html').replace(new RegExp(Object.keys(codes).join('|'), 'g'), key => codes[key])
const path = withCar ? '../build/EX30-scan-fit.html' : '../build/EX30-fit.html'
fs.mkdirSync('../build', {recursive:true})
fs.writeFileSync(path, html)
console.log(path, fs.statSync(path).size)
