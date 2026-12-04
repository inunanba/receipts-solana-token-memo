/* Offline workbench. User inputs are never executed, fetched, or promoted to VERIFIED. */
(() => {
  'use strict';
  const alphabet = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  const DISCLAIMER = 'Address match only, does not judge genuine or safe.';
  const LIMIT = 6000, ROW_LIMIT = 8;
  const fields = Object.freeze({
    pool_age_days: {label: 'Largest pool age at capture', unit: 'days', op: '>'},
    top_holder_pct: {label: 'Largest holder share (CoinGecko)', unit: '%', op: '<'},
    market_cap: {label: 'Market cap at capture (CoinGecko)', unit: 'USD'}
  });

  function validMint(s) {
    if (typeof s !== 'string' || s.length < 32 || s.length > 44) return false;
    let n = 0n;
    for (const c of s) {
      const d = alphabet.indexOf(c);
      if (d < 0) return false;
      n = n * 58n + BigInt(d);
    }
    const zeroes = s.length - s.replace(/^1+/, '').length;
    return zeroes + (n === 0n ? 0 : Math.ceil(n.toString(2).length / 8)) === 32;
  }

  const clean = x => typeof x === 'string' ? x.trim() : '';
  const norm = x => clean(x).normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '').slice(0, 100);
  const numeric = n => typeof n === 'number' && Number.isFinite(n) && n >= 0;
  const isSource = url => {try { const p = new URL(url); return p.protocol === 'https:' && ['coingecko.com','geckoterminal.com','solana.com','rpcpool.com'].some(host=>p.hostname===host||p.hostname.endsWith('.'+host)) && !p.username && !p.password; } catch { return false; }};
  const compare = (a,b) => !validMint(a) || !validMint(b) ? 'CANNOT COMPARE' : a === b ? 'ADDRESS MATCH' : 'DIFFERENT TOKEN';
  function distance(a, b) {
    let row = Array.from({length:b.length+1}, (_,j)=>j);
    for (let i=0;i<a.length;i++) {
      const next=[i+1];
      for(let j=0;j<b.length;j++) next.push(Math.min(row[j+1]+1, next[j]+1, row[j]+Number(a[i]!==b[j])));
      row=next;
    }
    return row[b.length];
  }
  function similarity(a,b) {
    const aName=norm(a.name), bName=norm(b.name);
    const names=aName&&bName ? distance(aName,bName) : null;
    let prefix=0,suffix=0;
    if(compare(a.mint,b.mint)==='DIFFERENT TOKEN'){
      const max=Math.min(a.mint.length,b.mint.length);
      while(prefix<max && a.mint[prefix]===b.mint[prefix]) prefix++;
      while(suffix<max-prefix && a.mint.at(-1-suffix)===b.mint.at(-1-suffix)) suffix++;
    }
    const len=Math.min(aName.length,bName.length);
    const closeName=names===0 || (len>=4 && names<=1) || (len>=9 && names<=2);
    return {names,prefix,suffix,warning: compare(a.mint,b.mint)==='DIFFERENT TOKEN' && (closeName || prefix>=4 || suffix>=4)};
  }
  function datum(s, key) {
    if (!Object.hasOwn(fields,key) || !s || !validMint(s.mint)) return null;
    const e=s.metrics?.[key];
    if (!e || !numeric(e.value) || (key==='top_holder_pct'&&e.value>100) || e.mint!==s.mint || !isSource(e.source)
        || e.unit!==fields[key].unit || !e.path || !/Z$/.test(e.at) || !Number.isFinite(Date.parse(e.at)) || !/^[0-9a-f]{64}$/.test(e.sha)) return null;
    return e;
  }
  function threshold(s, key, value) {
    if (!Object.hasOwn(fields,key) || !fields[key].op) return {outcome:'HOLD',reason:'This field is not a supported threshold rule.',e:null};
    const x=clean(value);
    const limit=/^\d{1,8}(?:\.\d{1,8})?$/.test(x) ? Number(x) : NaN;
    const e=datum(s,key);
    if (!e || !numeric(limit) || (key==='top_holder_pct' && limit>100))
      return {outcome:'HOLD',reason:e?'Enter a valid threshold.':'No usable evidence in this snapshot.',e};
    const pass=fields[key].op==='>' ? e.value>limit : e.value<limit;
    return {outcome:pass?'PASS':'HOLD',reason:pass?'Matches your rule.':'Your rule was not met.',e};
  }
  function paste(s, raw) {
    if(typeof raw!=='string'||raw.length>LIMIT) return {error:'Rewrite using the template (maximum 6,000 characters).'};
    let data;
    try { data=JSON.parse(raw); } catch { return {error:'Rewrite using the template: invalid JSON.'}; }
    if(!data || !Array.isArray(data.rows) || data.rows.length<1 || data.rows.length>ROW_LIMIT || !s || !validMint(s.mint) || data.mint!==s.mint)
      return {error:'Rewrite using the template with the selected mint and 1 to 8 rows.'};
    return {rows:data.rows.map(r=>{
      if(!r || typeof r!=='object' || Array.isArray(r) || !clean(r.statement) || r.statement.length>320 || !numeric(r.number)
        || !Object.hasOwn(fields,clean(r.field)) || typeof r.unit!=='string' || !clean(r.source))
        return {label:'REWRITE',reason:'Use the required statement, number, field, unit and source.'};
      const e=datum(s,r.field);
      if(!e || r.source!==e.source || r.unit!==e.unit)
        return {label:'HOLD · NO MATCHING EVIDENCE',reason:'No exact stored source and unit match. Pasted links are not fetched.',statement:r.statement};
      if(r.number!==e.value)
        return {label:'REMOVED · NUMBER DOES NOT MATCH',reason:'The supplied number does not equal the recorded field.',e};
      return {label:'HOLD · ONLY THE NUMBER MATCHES',reason:'The statement, changes over time and extra meaning were not verified.',statement:r.statement,e};
    })};
  }
  const strip = x => String(x??'').replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g,' ').replace(/[<>`\[\]|]/g,'');
  function share(s) {
    let out=['unverified share card, includes time and holds',''];
    if(!s || !validMint(s.mint)) return out.concat('HOLD: no valid snapshot.').join('\n');
    out.push(`Subject: ${strip(s.label)}`,`Solana mint: ${s.mint}`,s.synthetic?'Synthetic fixture, not live or a real token finding.':'Recorded snapshot, not live data.');
    for(const [key,f] of Object.entries(fields)){
      const e=datum(s,key);
      out.push(e?`- ${f.label}: ${e.value} ${e.unit}; UTC ${e.at}; source: ${e.source}; path: ${strip(e.path)}; SHA-256: ${e.sha}`:`- HOLD: ${f.label} has no usable recorded evidence.`);
    }
    for(const h of (Array.isArray(s.holds)?s.holds:[]).slice(0,5)) out.push('- HOLD reason: '+strip(h));
    out.push('No judgement of token authenticity or safety. Not financial advice.');
    return out.join('\n');
  }
  const api={validMint,compare,distance,similarity,threshold,paste,share,datum,fields,DISCLAIMER};
  if(typeof module==='object' && module.exports) module.exports=api;
  if(typeof document==='undefined') return;
  const root=document.querySelector('#c-workbench');
  if(!root) return;
  const data=JSON.parse(root.querySelector('script[type="application/json"]').textContent);
  const q=id=>root.querySelector('#'+id);
  const put=(id,value)=>{q(id).textContent=value;};
  const receipt=e=>e?`Stored: ${e.value} ${e.unit}\nUTC: ${e.at}\nSource: ${e.source}\nField: ${e.path}\nSHA-256: ${e.sha}`:'';
  let current=data.cases[0];
  for(const [i,s] of data.cases.entries()){const opt=document.createElement('option');opt.value=i;opt.textContent=s.label;q('wb-case').append(opt);}
  function copyContent(id,status){
    const box=q(id), payload=box.value;
    if(!navigator.clipboard?.writeText){box.focus();box.select();put(status,'Select and copy the text.');return;}
    navigator.clipboard.writeText(payload).then(()=>put(status,'Copied.'),()=>{box.focus();box.select();put(status,'Select and copy the text.');});
  }
  function reset(){
    current=data.cases[Number(q('wb-case').value)]||data.cases[0];
    put('wb-mint',current.mint);
    put('wb-match','');put('wb-policies','');put('wb-paste-result','');put('wb-share-status','');put('wb-template-status','');
    q('wb-ref').value='';q('wb-ref-name').value='';q('wb-paste-input').value='';
    q('wb-share-text').value=share(current);
    const key=['market_cap','pool_age_days','top_holder_pct'].find(k=>datum(current,k))||'pool_age_days', e=datum(current,key);
    q('wb-template').value=JSON.stringify({mint:current.mint,rows:[{statement:'Write a short statement here; never include secrets.',field:key,number:e?.value??0,unit:fields[key].unit,source:e?.source??'Paste a listed source URL'}]},null,2);
  }
  function highlight(el,value,s){
    const pre=s.prefix,suf=s.suffix, add=(t,mark=false)=>{if(t){if(mark){const m=document.createElement('mark');m.textContent=t;el.append(m);}else el.append(document.createTextNode(t));}};
    if(pre>=4)add(value.slice(0,pre),true);
    add(value.slice(pre>=4?pre:0,suf>=4?-suf:undefined));
    if(suf>=4)add(value.slice(-suf),true);
  }
  q('wb-case').onchange=reset;
  q('wb-compare').onclick=()=>{
    const user=clean(q('wb-ref').value), ref={mint:user,name:q('wb-ref-name').value}, verdict=compare(current.mint,user), box=q('wb-match');
    const s=similarity(current,ref);
    box.textContent=verdict+' · '+DISCLAIMER;
    if(verdict==='ADDRESS MATCH'&&norm(ref.name)&&norm(ref.name)!==norm(current.name)) box.append(document.createTextNode('\nDisplay names differ; address is unchanged.'));
    if(verdict==='DIFFERENT TOKEN'){
      if(s.warning) box.append(document.createTextNode('\nLook-alike signal, not an authenticity verdict.'));
      if(s.names!==null) box.append(document.createTextNode('\nName edit distance: '+s.names+'.'));
      box.append(document.createTextNode('\nSelected: '));highlight(box,current.mint,s);
      box.append(document.createTextNode('\nReference supplied by you: '));highlight(box,user,s);
    }
  };
  q('wb-example').onclick=()=>{q('wb-case').value=data.cases.length-1;reset();q('wb-ref').value=data.demo.ref.mint;q('wb-ref-name').value=data.demo.ref.name;q('wb-compare').click();};
  q('wb-rules').onclick=()=>{
    const rules=[['pool_age_days','wb-age'],['top_holder_pct','wb-holder']];
    put('wb-policies',rules.map(([key,id])=>{const a=threshold(current,key,q(id).value);return fields[key].label+': '+a.outcome+' · '+a.reason+(a.e?'\n'+receipt(a.e):'');}).join('\n\n'));
  };
  q('wb-copy-share').onclick=()=>copyContent('wb-share-text','wb-share-status');
  q('wb-copy-template').onclick=()=>copyContent('wb-template','wb-template-status');
  q('wb-verify-paste').onclick=()=>{
    const result=paste(current,q('wb-paste-input').value);
    put('wb-paste-result', result.error||result.rows.map((r,i)=>`Row ${i+1}: ${r.label}\n`+r.reason+(r.statement?'\n'+r.statement:'')+(r.e?'\n'+receipt(r.e):'')).join('\n\n'));
  };
  reset();
})();
