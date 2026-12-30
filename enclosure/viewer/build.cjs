const fs = require('node:fs')
const path = require('node:path')
const kit = path.resolve(__dirname, '../two-feet')
const build = path.resolve(__dirname, '../build')

// Both entry points use the same viewer and its sibling downloads.
process.chdir(path.join(kit, 'source'))
const keys = require('../two-feet/source/link.cjs')
fs.mkdirSync(build, {recursive:true})
const html = process.argv.includes('--scan') ? 'EX30-scan-fit.html' : 'EX30-fit.html'
for(const file of [html, 'EX30-cardboard.pdf', ...keys.map(k=>'EX30-'+k+'.step')]) {
  fs.copyFileSync(path.join(kit, file), path.join(build, file))
}
