const t=require('node:test'), a=require('node:assert/strict'), w=require('../receipts/workbench.js');
const mint='DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263';
const other=mint.slice(0,18)+'1'+mint.slice(19);
const source='https://api.coingecko.com/api/v3/coins/solana/contract/'+mint;
const e={mint,value:25,unit:'days',path:'example/age',at:'2026-12-03T04:13:00Z',sha:'a'.repeat(64),source};
const row={field:'pool_age_days',number:25,unit:'days',statement:'It doubled to 25 days.',source};
const s={label:'Local fixture', mint, metrics:{pool_age_days:e},holds:['Missing holder data']};
const input=(r=row,m=mint)=>JSON.stringify({mint:m,rows:[r]});
t('addresses are complete case-sensitive Solana keys',()=>{
  a.equal(w.compare(mint,mint),'ADDRESS MATCH'); a.equal(w.compare(mint,other),'DIFFERENT TOKEN');
  a.equal(w.compare(mint,'O'+mint.slice(1)),'CANNOT COMPARE');
  a.equal(w.compare(mint,mint.replace('X','x')),'DIFFERENT TOKEN');
  a.equal(w.validMint('1'.repeat(31)),false);
});
t('single edit and overlapping address edges are warnings, not identity',()=>{
  const results=w.similarity({mint,name:'Example Dollar'},{mint:other,name:'Example D0llar'});
  a.equal(results.names,1);a.ok(results.warning && results.prefix>=4 && results.suffix>=4);
  a.equal(w.similarity({mint,name:'Example Dollar'},{mint,name:'Example D0llar'}).warning,false);
});
t('rules hold missing data and exact boundary',()=>{
  a.equal(w.threshold(s,'pool_age_days','24').outcome,'PASS');
  a.equal(w.threshold(s,'pool_age_days','25').outcome,'HOLD');
  a.equal(w.threshold(s,'pool_age_days','Infinity').outcome,'HOLD');
  a.equal(w.threshold(s,'top_holder_pct','15').outcome,'HOLD');
  a.equal(w.threshold(s,'market_cap','15').outcome,'HOLD');
});
t('sharing disclaims verification, includes mint, time and holds',()=>{
  const card=w.share(s);a.ok(card.startsWith('unverified share card, includes time and holds\n'));
  for(const key of [mint,e.at,e.source,'HOLD: Largest holder share','HOLD reason: Missing holder data'])a.ok(card.includes(key));
  a.ok(w.share({...s,synthetic:true}).includes('Synthetic fixture'));
});
t('external statement stays on hold even with exact numeric evidence',()=>{
  const r=w.paste(s,input()).rows[0];a.match(r.label,/^HOLD/);a.equal(r.statement,row.statement);
  a.equal(r.e.value,25);
});
t('bad numbers removed, untrusted URLs or units held, malformed limited',()=>{
  a.match(w.paste(s,input({...row,number:24})).rows[0].label,/^REMOVED/);
  a.equal(w.paste(s,input({...row,number:24})).rows[0].statement,undefined);
  a.match(w.paste(s,input({...row,source:'https://malicious.invalid'})).rows[0].label,/^HOLD/);
  a.match(w.paste(s,input({...row,unit:'months'})).rows[0].label,/^HOLD/);
  a.equal(w.paste(s,input({...row,field:'__proto__'})).rows[0].label,'REWRITE');
  for(const r of ['{','0'.repeat(6500),input(row,other),JSON.stringify({mint,rows:Array(9).fill(row)})])a.ok(w.paste(s,r).error);
});
