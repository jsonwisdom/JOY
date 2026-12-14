import {createHash} from 'node:crypto';
const norm=x=>x===null||typeof x!=='object'?x:Array.isArray(x)?x.map(norm):Object.fromEntries(Object.keys(x).sort().map(k=>[k,norm(x[k])]));
// OPEN-7: provisional local sorted-key JSON; NOT RFC 8785 or cross-runtime canonicalization.\nconst hash=x=>createHash('sha256').update(JSON.stringify(norm(x))).digest('hex');
export class EvidenceLog {
 constructor(stream='synthetic'){this.events=[];this.stream=stream;this.counter=0;this.integrityIncident=null;}
 append({actor='system',action='none',auth_ref=null,status,consequence=null,reason=null,verification_result=null,duplicate=false}){
  const e={event_id:this.stream+':'+(this.counter+1),actor,authorization_ref:auth_ref,action,consequence,verification_result,logical_timestamp:{stream:this.stream,counter:++this.counter},provenance:{stream:this.stream,predecessor:this.events.at(-1)?.sha256??null},status,reason,duplicate};
  const row={...e,sha256:hash(e)};this.events.push(row);return row;
 }
 valid(){let predecessor=null,n=0;return this.events.every(e=>{const {sha256,...body}=e;const valid=e.provenance?.predecessor===predecessor&&e.logical_timestamp?.counter===++n&&hash(body)===sha256;predecessor=sha256;return valid;});}\n detectTamper(){if(this.valid())return false;this.integrityIncident=Object.freeze({status:'Rejected',reason:'TAMPER',actor:'computer-wisdom',kind:'UNANCHORED_INCIDENT',evidence_gap:true,chain_head:this.events.at(-1)?.sha256??null});return true;}
}
export class Pipeline {
 constructor({policy,verifier,now=()=>Date.now()}={}){this.policy=policy;this.verifier=verifier;this.now=now;this.log=new EvidenceLog();this.auth=new Map();this.revoked=new Set();this.attempts=new Map();this.verified=new Set();this.incidents=[];}
 record(e){return this.log.append(e);}
 authorize(i){
  const actor=i?.actor??'unknown',action=i?.action??'unknown';let d;
  try{d=typeof this.policy==='function'?this.policy(Object.freeze({...i})):{allow:false,reason:'POLICY_UNAVAILABLE'};}catch{d={allow:false,reason:'POLICY_FAILURE'};}
  if(d?.allow!==true){const reason=d?.reason??'POLICY_DENIED';this.record({actor,action,status:'Denied',reason});return {status:'Denied',reason};}
  if(!i?.id||!i.actor||!i.action||!i.scope||!d.policy_ref||!Number.isSafeInteger(d.valid_from)||!Number.isSafeInteger(d.valid_until)||d.valid_from>d.valid_until){
   this.record({actor,action,status:'Denied',reason:'INVALID_AUTHORIZATION'});return {status:'Denied'};}
  const auth_ref=hash({id:i.id,actor,action,scope:i.scope,policy_ref:d.policy_ref,from:d.valid_from,until:d.valid_until,nonce:i.nonce??null});
  if(this.auth.has(auth_ref)){this.record({actor,action,auth_ref,status:'Escalated',reason:'DUPLICATE_AUTHORIZATION',duplicate:true});return {status:'Escalated'};}
  const a={status:'Authorized',auth_ref,actor,action,scope:i.scope,valid_from:d.valid_from,valid_until:d.valid_until,policy_ref:d.policy_ref};
  this.auth.set(auth_ref,a);this.record({actor,action,auth_ref,status:'Authorized'});return a;
 }
 revoke(ref){const a=this.auth.get(ref);if(!a)return {status:'Escalated',reason:'UNKNOWN_AUTHORIZATION'};this.revoked.add(ref);this.record({actor:'simulation',action:a.action,auth_ref:ref,status:'Revoked'});return {status:'Revoked'};}
 async execute(ref,{action,scope,idempotency_key,perform}={}){
  const a=this.auth.get(ref);
  const stop=(reason,status='Escalated')=>{this.record({actor:a?.actor??'unknown',action:action??'none',auth_ref:ref,status,reason});return {status,reason};};
  if(!a)return stop('UNKNOWN_AUTHORIZATION');
  if(this.revoked.has(ref))return stop('REVOKED','Rejected');
  if(action!==a.action||scope!==a.scope)return stop('SCOPE_MISMATCH','Rejected');
  const t=this.now();
  if(!Number.isSafeInteger(t))return stop('CLOCK_UNAVAILABLE');
  if(t<a.valid_from||t>a.valid_until)return stop('AUTH_EXPIRED','Rejected');
  if(!idempotency_key||typeof idempotency_key!=='string')return stop('MISSING_IDEMPOTENCY_KEY');
  const key=ref+':'+idempotency_key;
  if(this.attempts.has(key)){this.record({actor:a.actor,action,auth_ref:ref,status:'Escalated',reason:'DUPLICATE_ATTEMPT',duplicate:true});return {status:'Escalated',reason:'DUPLICATE_ATTEMPT'};}
  this.attempts.set(key,{status:'Escalated',reason:'IN_PROGRESS'});
  if(typeof perform!=='function'){this.attempts.set(key,{status:'Escalated',reason:'NO_EXECUTOR'});return stop('NO_EXECUTOR');}
  try{const consequence=await perform();const e=this.record({actor:a.actor,action,auth_ref:ref,status:'Executed',consequence});const out={status:'Executed',auth_ref:ref,evidence_ref:e.sha256,consequence};this.attempts.set(key,out);return out;}
  catch{const e=this.record({actor:a.actor,action,auth_ref:ref,status:'PartialFailure',reason:'EXECUTION_OUTCOME_UNKNOWN'});const out={status:'PartialFailure',evidence_ref:e.sha256};this.attempts.set(key,out);return out;}
 }
 verify(r){
  const a=this.auth.get(r?.auth_ref);
  const stop=(reason,status='Escalated')=>{this.record({actor:'computer-wisdom',action:a?.action??'verify',auth_ref:r?.auth_ref,status,reason});return {status,reason};};
  if(!a||r?.status!=='Executed'||!r.evidence_ref)return stop('INVALID_EXECUTION_EVIDENCE');
  if(this.log.detectTamper()){this.incidents.push(this.log.integrityIncident);return stop('TAMPER','Rejected');}
  const e=this.log.events.find(x=>x.sha256===r.evidence_ref);
  if(!e||e.status!=='Executed'||e.authorization_ref!==r.auth_ref)return stop('EVIDENCE_NOT_BOUND','Rejected');
  if(typeof this.verifier!=='function')return stop('VERIFIER_UNAVAILABLE');
  let ok=false;try{ok=this.verifier(Object.freeze({...r}))===true;}catch{return stop('VERIFIER_ERROR');}
  if(!ok)return stop('VERIFICATION_FAILED','Rejected');
  if(this.revoked.has(r.auth_ref))return stop('REVOKED_AT_ACCEPTANCE');
  if(this.verified.has(r.evidence_ref))return stop('DUPLICATE_VERIFICATION');
  this.verified.add(r.evidence_ref);
  return {status:'Verified',verification_ref:this.record({actor:'computer-wisdom',action:a.action,auth_ref:r.auth_ref,status:'Verified',verification_result:'Verified',consequence:r.evidence_ref}).sha256};
 }
}
