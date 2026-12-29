const fs = require('node:fs')
const path = require('node:path')
const kit = path.resolve(__dirname, '../two-feet')
const build = path.resolve(__dirname, '../build')

// Both entry points use the same viewer and its sibling downloads.
process.chdir(path.join(kit, 'source'))
require('../two-feet/source/link.cjs')
fs.mkdirSync(build, {recursive:true})
const html = process.argv.includes('--scan') ? 'EX30-scan-fit.html' : 'EX30-fit.html'
for(const file of [html, 'EX30-cardboard.pdf', 'EX30-10-high.step', 'EX30-10.step', 'EX30-8.step']) {
  fs.copyFileSync(path.join(kit, file), path.join(build, file))
}
