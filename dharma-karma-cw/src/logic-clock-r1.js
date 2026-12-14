// LMFAO67 003-C-R1: additive synthetic logical clock. No I/O or wall-clock-derived counters.
// Caller-provided digests are identifiers only; authenticated payload integrity is OUT OF SCOPE.
const MAX = Number.MAX_SAFE_INTEGER;
const ALLOWED = /^[A-Za-z0-9._:-]{1,64}$/;
const BLOCKED = new Set(['__proto__', 'constructor', 'prototype']);
const ID_RE = /^[A-Za-z0-9._:-]{1,128}$/;
const HEX64 = /^[0-9a-f]{64}$/;
const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
const plain = x => x!==null && typeof x==='object' && !Array.isArray(x) && (Object.getPrototypeOf(x)===Object.prototype || Object.getPrototypeOf(x)===null);
const keysAre = (x,allowed) => plain(x) && Object.keys(x).every(k=>allowed.includes(k));
const int = n => Number.isSafeInteger(n) && n>=0 && n<=MAX;
const node = n => typeof n==='string' && ALLOWED.test(n) && !BLOCKED.has(n);
const idOk = s => typeof s==='string' && ID_RE.test(s) && !BLOCKED.has(s);
const digestOk = s => typeof s==='string' && HEX64.test(s);
const strarr = x => Array.isArray(x) && x.every(idOk) && new Set(x).size===x.length;
const vecOk = x => plain(x) && Object.entries(x).every(([k,v])=>node(k)&&int(v));
const mapObj = o => Object.assign(Object.create(null),o);
const err = error => ({ok:false,error});
const ok = value => ({ok:true,value});
const cmp = (a,b) => a<b ? -1 : a>b ? 1 : 0;

// Missing evidence makes vector comparisons unknown rather than manufacturing concurrency.
export function classify(a,b,{complete=false}={}) {
  if(!complete || !vecOk(a) || !vecOk(b)) return 'unknown';
  let lt=false,gt=false;
  for(const k of new Set([...Object.keys(a),...Object.keys(b)])) {
    const x=own(a,k)?a[k]:0,y=own(b,k)?b[k]:0;
    if(x<y)lt=true;else if(x>y)gt=true;
  }
  return lt&&gt?'concurrent':lt?'before':gt?'after':'equal';
}

// Kahn's algorithm with a lexicographic ready set: canonical linear extension.
// No pairwise comparator is used as a substitute for causal graph constraints.
export function topologicalOrder(events) {
  if(!Array.isArray(events) || !events.every(e=>keysAre(e,['id','preds'])&&idOk(e.id)&&strarr(e.preds)))return err('INVALID_GRAPH');
  const m=new Map();
  for(const e of events) {if(m.has(e.id))return err('DUPLICATE_ID');m.set(e.id,e.preds);}
  for(const [id,preds] of m)for(const p of preds)if(!m.has(p))return err('UNKNOWN_CAUSAL_EVIDENCE');
  const indeg=new Map([...m.keys()].map(k=>[k,0]));
  const children=new Map([...m.keys()].map(k=>[k,[]]));
  for(const [id,preds] of m)for(const p of preds){indeg.set(id,indeg.get(id)+1);children.get(p).push(id);}
  const ready=[...indeg].filter(([,d])=>d===0).map(([k])=>k).sort(cmp), out=[];
  while(ready.length){const next=ready.shift();out.push(next);for(const child of children.get(next)){const d=indeg.get(child)-1;indeg.set(child,d);if(d===0){ready.push(child);ready.sort(cmp);}}}
  return out.length===m.size?ok({ids:out,causal:false,kind:'DETERMINISTIC_LINEAR_EXTENSION'}):err('CAUSAL_CYCLE');
}

const evOk = e => keysAre(e,['id','digest','kind','preds','lamport','vector','sendId','physical']) && idOk(e.id)&&digestOk(e.digest)&&['local','send','recv'].includes(e.kind)&&strarr(e.preds)&&(!own(e,'physical')||typeof e.physical==='number'&&Number.isFinite(e.physical))&&
  (e.kind==='recv' ? idOk(e.sendId)&&e.id!==e.sendId&&e.preds.includes(e.sendId)&&int(e.lamport)&&vecOk(e.vector) : !own(e,'sendId')&&!own(e,'lamport')&&!own(e,'vector'));
const stateOk = s => {
  if(!keysAre(s,['schema','node','lamport','vector','seen','preds','physical'])||s.schema!=='logic-clock-r1'||!node(s.node)||!int(s.lamport)||!vecOk(s.vector)||!own(s.vector,s.node)||!Array.isArray(s.seen)||!plain(s.preds)||!plain(s.physical))return false;
  if(!s.seen.every(x=>keysAre(x,['id','digest'])&&idOk(x.id)&&digestOk(x.digest)))return false;
  const ids=s.seen.map(x=>x.id);if(new Set(ids).size!==ids.length)return false;
  if(!Object.keys(s.preds).every(idOk)||!Object.keys(s.physical).every(idOk)||Object.keys(s.preds).length!==ids.length)return false;
  const idset=new Set(ids);
  for(const [k,v] of Object.entries(s.preds))if(!idset.has(k)||!strarr(v)||!v.every(x=>idset.has(x)))return false;
  for(const [k,v] of Object.entries(s.physical))if(!idset.has(k)||typeof v!=='number'||!Number.isFinite(v))return false;
  return topologicalOrder(ids.map(id=>({id,preds:s.preds[id]}))).ok;
};
const copy = s => ({schema:s.schema,node:s.node,lamport:s.lamport,vector:mapObj(s.vector),seen:s.seen.map(e=>({...e})),preds:mapObj(Object.fromEntries(Object.entries(s.preds).map(([k,v])=>[k,[...v]]))),physical:mapObj(s.physical)});
export class LogicClockR1 {
  #s;#seen;
  constructor(n){if(!node(n))throw Error('BAD_NODE');this.#s={schema:'logic-clock-r1',node:n,lamport:0,vector:mapObj({[n]:0}),seen:[],preds:mapObj({}),physical:mapObj({})};this.#seen=new Map();}
  checkpoint(){return copy(this.#s);}
  static restore(x){if(!stateOk(x))return err('BAD_CHECKPOINT');const c=new LogicClockR1(x.node);c.#s=copy(x);c.#seen=new Map(x.seen.map(e=>[e.id,e.digest]));return ok(c);}
  #accept(e,receiving){
    if(!evOk(e)||receiving !== (e.kind==='recv'))return err('INVALID_EVENT');
    if(this.#seen.has(e.id))return err(this.#seen.get(e.id)===e.digest?'DUPLICATE_EVENT':'ID_CONFLICT');
    if(e.preds.some(p=>!this.#seen.has(p)))return err('MISSING_CAUSAL_EVIDENCE');
    const next=copy(this.#s), local=this.#s.node;
    if(receiving){
      for(const [k,v] of Object.entries(e.vector))next.vector[k]=Math.max(next.vector[k]??0,v);
      next.lamport=Math.max(next.lamport,e.lamport);
    }
    if(next.lamport>=MAX||next.vector[local]>=MAX)return err('CLOCK_OVERFLOW');
    next.lamport++;next.vector[local]++;
    next.seen.push({id:e.id,digest:e.digest});next.preds[e.id]=[...e.preds];
    if(own(e,'physical'))next.physical[e.id]=e.physical;
    // Validate resulting DAG BEFORE mutation; never introduce a cycle silently.
    if(!stateOk(next))return err('INVALID_CAUSAL_STATE');
    this.#s=next;this.#seen.set(e.id,e.digest);return ok(this.checkpoint());
  }
  local(e){return this.#accept(e,false);}
  receive(e){return this.#accept(e,true);}
}
