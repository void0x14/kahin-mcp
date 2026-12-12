const fs = require('fs');
const path = process.argv[2];
const pats = process.argv.slice(3).map(p => new RegExp(p));
const L = fs.readFileSync(path, 'utf8').split('\n');
L.forEach((l, i) => {
  if (pats.some(p => p.test(l))) console.log((i + 1) + ': ' + l.trim().slice(0, 130));
});
