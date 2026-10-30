(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.PokerPlayer=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const styles=['balanced','calling_station','overfolder','maniac','tight','random'];
  function normalize(data){
    if(!data||typeof data!=='object'||Object.keys(data).sort().join(',')!=='confidence,name,weights')throw Error('Player model needs name, weights, and confidence only.');
    if(typeof data.name!=='string'||!data.name.trim()||data.name.trim().length>60||/[\x00-\x1f]/.test(data.name))throw Error('Enter a player name with 1–60 characters.');
    if(!data.weights||Object.keys(data.weights).sort().join(',')!==[...styles].sort().join(','))throw Error('Specify all six player style weights.');
    const weights=styles.map(key=>data.weights[key]);
    if(!weights.every(w=>typeof w==='number'&&Number.isFinite(w)&&w>=0&&w<=100)||weights.reduce((a,b)=>a+b,0)<=0)throw Error('Style weights must be between 0 and 100, with a positive total.');
    if(typeof data.confidence!=='number'||!Number.isFinite(data.confidence)||data.confidence<0||data.confidence>1)throw Error('Assumption strength must be between 0 and 100%.');
    const total=weights.reduce((a,b)=>a+b,0);
    return {name:data.name.trim(),weights:Object.fromEntries(styles.map((key,i)=>[key,weights[i]/total])),confidence:data.confidence};
  }
  function preset(name){return {name:name==='unknown'?'Custom player':name.replaceAll('_',' '),weights:Object.fromEntries(styles.map(key=>[key,name==='unknown'?1:key===name?100:0])),confidence:name==='unknown'?0:1};}
  return {styles,normalize,preset};
});
