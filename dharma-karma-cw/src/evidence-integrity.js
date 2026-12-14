// LMFAO67 Batch 002: isolated evidence integrity candidate.
// OPEN-7: RFC 8785 proposed; NOT a migration of Build 001's historical hashes.
// No networking, signing, persistence, Cloudflare calls, or production actions.
import {createHash} from 'node:crypto';

export const STATUS = Object.freeze(['Denied','Authorized','Executed','Verified','Rejected','Escalated','PartialFailure','Revoked']);
const STATUS_SET = new Set(STATUS);
const ALWAYS = ['event_id','actor','action','logical_timestamp','provenance','sha256','status'];
const NEED_AUTH = new Set(['Executed','PartialFailure','Verified']);
const NEED_CONSEQUENCE = new Set(['Executed','PartialFailure','Verified']);
const NEED_VERIFY = new Set(['Verified','Rejected']);
const HEX64 = /^[a-f0-9]{64}$/;
const text = x => typeof x === 'string' && x.length > 0;
const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
const plain = x => x !== null && typeof x === 'object' && !Array.isArray(x) && (Object.getPrototypeOf(x)===Object.prototype || Object.getPrototypeOf(x)===null);

function unicodeOk(s) {
  for(let i=0;i<s.length;i++) {
    const n=s.charCodeAt(i);
    if(n>=0xD800 && n<=0xDBFF) {
      const next=s.charCodeAt(++i);
      if(!(next>=0xDC00 && next<=0xDFFF)) return false;
    } else if(n>=0xDC00 && n<=0xDFFF) return false;
  }
  return true;
}

// RFC 8785 candidate for I-JSON JavaScript objects; duplicate properties in
// raw JSON MUST be checked by a parser before reaching this API (OPEN).
export function jcs(value) {
  const active = new Set();
  const enc = x => {
    if(x===null) return 'null';
    switch(typeof x) {
      case 'boolean': return x?'true':'false';
      case 'number':
        if(!Number.isFinite(x)) throw Error('JCS_NON_FINITE');
        return JSON.stringify(x); // -0 -> 0; ECMAScript number representation.
      case 'string':
        if(!unicodeOk(x)) throw Error('JCS_INVALID_UNICODE');
        return JSON.stringify(x);
      case 'object': {
        if(active.has(x)) throw Error('JCS_CYCLE');
        if(!Array.isArray(x) && !plain(x)) throw Error('JCS_NOT_PLAIN_OBJECT');
        active.add(x);
        try {
          if(Array.isArray(x)) {
            if(Object.keys(x).length!==x.length) throw Error('JCS_SPARSE_OR_EXTRA_ARRAY_PROPERTIES');
            return '['+x.map(enc).join(',')+']';
          }
          const keys=Object.keys(x).sort(); // UTF-16 code units, RFC 8785 3.2.3
          for(const key of keys) if(!unicodeOk(key)) throw Error('JCS_INVALID_UNICODE_KEY');
          return '{'+keys.map(key=>JSON.stringify(key)+':'+enc(x[key])).join(',')+'}';
        } finally {active.delete(x);}
      }
      default: throw Error('JCS_UNSUPPORTED_'+typeof x);
    }
  };
  return enc(value);
}
export function canonicalRecord(record) {
  if(!plain(record)) throw Error('RECORD_NOT_PLAIN_OBJECT');
  const body=Object.create(null);
  for(const k of Object.keys(record)) if(k!=='sha256') body[k]=record[k];
  return jcs(body);
}
export function hashRecord(record) {
  return createHash('sha256').update(canonicalRecord(record),'utf8').digest('hex');
}

export function validateFields(r) {
  const errors=[];
  if(!plain(r)) return ['RECORD_INVALID'];
  for(const f of ALWAYS) if(!own(r,f) || r[f]===undefined) errors.push('MISSING:'+f);
  if(!STATUS_SET.has(r.status)) errors.push('UNKNOWN_STATUS');
  if(!text(r.event_id)) errors.push('EVENT_ID_INVALID');
  if(!text(r.actor)) errors.push('ACTOR_INVALID');
  if(!text(r.action)) errors.push('ACTION_INVALID');
  if(typeof r.sha256!=='string' || !HEX64.test(r.sha256)) errors.push('HASH_FORMAT_INVALID');
  if(!plain(r.provenance) || !text(r.provenance.source) || !text(r.provenance.stream_id) ||
     !Number.isSafeInteger(r.provenance.chain_position) || r.provenance.chain_position < 0 ||
     !text(r.provenance.predecessor_ref)) errors.push('PROVENANCE_INVALID');
  if(!plain(r.logical_timestamp) || !text(r.logical_timestamp.stream) ||
     !Number.isSafeInteger(r.logical_timestamp.counter) || r.logical_timestamp.counter<0 ||
     r.logical_timestamp.stream!==r.provenance?.stream_id) errors.push('LOGIC_CLOCK_INVALID');
  if(NEED_AUTH.has(r.status) && !text(r.authorization_ref)) errors.push('AUTH_REF_REQUIRED');
  if(r.status==='Denied' && r.reason==='NO_AUTH' && own(r,'authorization_ref')) errors.push('DENIED_NO_AUTH_REF');
  if(NEED_CONSEQUENCE.has(r.status) && (r.consequence===null || r.consequence===undefined)) errors.push('CONSEQUENCE_REQUIRED');
  if(r.status==='Denied' && r.consequence!==null && r.consequence!==undefined) errors.push('DENIED_CONSEQUENCE_FORBIDDEN');
  if(NEED_VERIFY.has(r.status) && (r.verification_result===null || r.verification_result===undefined)) errors.push('VERIFICATION_RESULT_REQUIRED');
  if(!NEED_VERIFY.has(r.status) && r.verification_result!==null && r.verification_result!==undefined) errors.push('UNEXPECTED_VERIFICATION_RESULT');
  return errors;
}
export function validateHash(r) {
  try {
    const expected=hashRecord(r);
    return {ok: r.sha256===expected, expected, actual:r.sha256};
  } catch(e) { return {ok:false, reason:String(e.message), actual:r?.sha256??null}; }
}

// Array order is the presented original record order; NEVER sort before checking.
// Cross-stream order is not inferred from lexical names or wall-clock time.
export function verifyChain(records,{expectedHeads=null}={}) {
  if(!Array.isArray(records)) return {ok:false, incidents:[{type:'INVALID_INPUT'}]};
  if(records.length===0) return {ok:false, incidents:[{type:'EMPTY_CHAIN'}], heads:{}};
  const incidents=[], streams=new Map(), ids=new Set();
  const fault=(type, r, details={})=>incidents.push({type, event_id:r?.event_id??null,stream:r?.provenance?.stream_id??null,...details});
  for(const r of records) {
    if(!plain(r)){fault('INVALID_RECORD',r);continue;}
    if(ids.has(r.event_id))fault('DUPLICATE_EVENT_ID',r);else ids.add(r.event_id);
    const fields=validateFields(r); for(const e of fields)fault('FIELD_ERROR',r,{reason:e});
    const h=validateHash(r);if(!h.ok)fault('TAMPER',r,{reason:h.reason??'HASH_MISMATCH'});
    const sid=r.provenance?.stream_id;
    if(!text(sid)){fault('UNKNOWN_STREAM',r);continue;}
    const prev=streams.get(sid);
    const pos=r.provenance?.chain_position;
    const predecessor=r.provenance?.predecessor_ref;
    if(!prev) {
      if(pos!==0)fault('TRUNCATION',r,{reason:'GENESIS_POSITION_MISSING'});
      if(predecessor!=='GENESIS')fault('TRUNCATION',r,{reason:'GENESIS_HASH_MISSING'});
    } else {
      if(pos!==prev.pos+1)fault('REORDER_OR_GAP',r,{expected_position:prev.pos+1,observed_position:pos});
      if(predecessor!==prev.hash)fault('PREDECESSOR_MISMATCH',r,{expected:prev.hash,actual:predecessor});
      // Each individual stream has a total monotonic order. Equal counter is replay.
      if(!Number.isSafeInteger(r.logical_timestamp?.counter) || r.logical_timestamp.counter<=prev.counter)
        fault('NON_MONOTONIC',r);
    }
    streams.set(sid,{pos,hash:r.sha256,counter:r.logical_timestamp?.counter});
  }
  if(expectedHeads!==null) {
    for(const [sid,expected] of Object.entries(expectedHeads)) {
      const head=streams.get(sid);
      if(!head || head.hash!==expected.hash || head.pos!==expected.position)
        incidents.push({type:'ANCHOR_MISMATCH',stream:sid,expected,actual:head??null});
    }
  }
  return {ok:incidents.length===0,incidents,heads:Object.fromEntries([...streams].map(([k,v])=>[k,{hash:v.hash,position:v.pos}]))};
}

// An incident is sealed in an INDEPENDENT incident stream with its own genesis.
// The corrupted record is only referenced in consequence, never as chain parent.
// Operator-supplied counter is a logical timestamp, NOT Date.now().
export function makeIncident({fault,target,actor='system:verifier',event_id,stream_id='incident',counter,position,predecessor_ref}) {
  if(!text(fault)||!text(event_id)||!Number.isSafeInteger(counter)||counter<0||
    !Number.isSafeInteger(position)||position<0||!text(predecessor_ref)) throw Error('INCIDENT_ARGUMENTS_INVALID');
  const r={event_id,actor,authorization_ref:null,action:'incident:'+fault,
    consequence:{fault,target},verification_result:null,logical_timestamp:{stream:stream_id,counter},
    provenance:{source:'evidence-integrity-batch002',stream_id,predecessor_ref,chain_position:position},status:'Escalated'};
  return {...r,sha256:hashRecord(r)};
}
