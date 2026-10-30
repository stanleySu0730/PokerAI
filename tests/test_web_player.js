const assert=require('node:assert/strict');
const {styles,normalize,preset}=require('../pokerai/web/static/player.js');
const model={name:'  Table regular  ',weights:Object.fromEntries(styles.map(key=>[key,key==='calling_station'?70:key==='overfolder'?30:0])),confidence:0.65};
const parsed=normalize(model);
assert.equal(parsed.name,'Table regular');assert.equal(parsed.weights.calling_station,0.7);assert.equal(parsed.weights.overfolder,0.3);
for(const invalid of [null,{}, {...model,extra:true},{...model,name:''},{...model,name:'a\n'},
  {...model,confidence:NaN},{...model,confidence:1.01},{...model,confidence:true},
  {...model,weights:{...model.weights,balanced:'1'}},{...model,weights:Object.fromEntries(styles.map(key=>[key,0]))}])assert.throws(()=>normalize(invalid));
for(const name of ['unknown',...styles]){const spec=normalize(preset(name));assert.ok(Math.abs(Object.values(spec.weights).reduce((a,b)=>a+b)-1)<1e-12);}
assert.equal(normalize(preset('unknown')).confidence,0);
console.log('Player schema checks passed: normalized weights, presets, and invalid inputs.');
