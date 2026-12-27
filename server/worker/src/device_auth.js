import { buildVerificationUri, createUserCode, deviceExpiresAt, DEVICE_CODE_TTL_MS, DEVICE_POLL_INTERVAL, normalizeUserCode } from "./device_auth_logic.js";

const encoder = new TextEncoder();
function json(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: {
    "Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store","Pragma":"no-cache",
    "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
    "Access-Control-Allow-Origin":"*","Access-Control-Allow-Methods":"GET, POST, OPTIONS",
    "Access-Control-Allow-Headers":"Authorization, Content-Type"
  }});
}
function hex(bytes) { return Array.from(bytes, x => x.toString(16).padStart(2,"0")).join(""); }
function b64url(bytes) {
  let binary = ""; for (const value of bytes) binary += String.fromCharCode(value);
  return btoa(binary).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/g,"");
}
function randomToken() { const bytes=new Uint8Array(32); crypto.getRandomValues(bytes); return b64url(bytes); }
async function sha(value) { return hex(new Uint8Array(await crypto.subtle.digest("SHA-256",encoder.encode(value)))); }
async function startLimited(request, env) {
  const ip=request.headers.get("CF-Connecting-IP") || "unknown";
  const key=await sha([env.RATE_LIMIT_PEPPER || "darkz-device-login-v1",ip,"device-start"].join(":"));
  const now=Math.floor(Date.now()/1000);
  const row=await env.DB.prepare("SELECT window_started,hits FROM rate_limits WHERE key=?").bind(key).first();
  if (!row || now-Number(row.window_started)>=60) {
    await env.DB.prepare("INSERT INTO rate_limits (key,window_started,hits) VALUES (?,?,1) ON CONFLICT(key) DO UPDATE SET window_started=excluded.window_started,hits=1").bind(key,now).run();
    return false;
  }
  if (Number(row.hits)>=8) return true;
  await env.DB.prepare("UPDATE rate_limits SET hits=hits+1 WHERE key=?").bind(key).run();
  return false;
}
function safeUser(u) {
  return {id:u.id,username:u.username,dark_points:Number(u.dark_points||0),avatar_id:u.avatar_id||"knight",
    created_at:u.created_at,rapid_rating:Number(u.rapid_rating??1200),rapid_rated_games:Number(u.rapid_rated_games||0),
    rapid_wins:Number(u.rapid_wins||0),rapid_draws:Number(u.rapid_draws||0),rapid_losses:Number(u.rapid_losses||0),
    rapid_peak_rating:Number(u.rapid_peak_rating??u.rapid_rating??1200)};
}
async function body(request) { return request.json().catch(()=>({})); }

export async function startDeviceAuthorization(request,env) {
  if (await startLimited(request,env)) return json({error:"Too many device login requests. Wait one minute and try again."},429);
  const now = new Date().toISOString();
  const staleBefore = new Date(Date.now() - 86400000).toISOString();
  await env.DB.prepare(
    "DELETE FROM device_authorizations WHERE expires_at < ? OR " +
    "(status IN ('denied','consumed','expired') AND created_at < ?)"
  ).bind(now, staleBefore).run();
  const input=await body(request);
  const label=typeof input.device_label==="string" ? input.device_label.trim().slice(0,64)||"R36S / ArkOS" : "R36S / ArkOS";
  for (let attempt=0;attempt<4;attempt+=1) {
    const secret=new Uint8Array(32), random=new Uint8Array(16); crypto.getRandomValues(secret); crypto.getRandomValues(random);
    const deviceCode=b64url(secret), userCode=createUserCode(random), now=new Date().toISOString(), expires=deviceExpiresAt();
    try {
      await env.DB.prepare("INSERT INTO device_authorizations (device_code_hash,user_code,device_label,status,created_at,expires_at) VALUES (?,?,?,'pending',?,?)")
        .bind(await sha(deviceCode),userCode,label,now,expires).run();
      const origin=new URL(request.url).origin;
      return json({device_code:deviceCode,user_code:userCode.slice(0,4)+"-"+userCode.slice(4),
        verification_uri:origin+"/device",verification_uri_complete:buildVerificationUri(origin,userCode),
        interval:DEVICE_POLL_INTERVAL,expires_in:DEVICE_CODE_TTL_MS/1000,device_label:label},201);
    } catch (error) { if (!String(error).toLowerCase().includes("unique")) throw error; }
  }
  return json({error:"Could not allocate a device code. Try again."},503);
}

export async function getDeviceAuthorizationInfo(request,env) {
  let code;
  try { code=normalizeUserCode(new URL(request.url).searchParams.get("code")||""); }
  catch (_) { return json({error:"Enter the eight-character code shown on your R36S."},400); }
  const row=await env.DB.prepare("SELECT device_label,status,expires_at FROM device_authorizations WHERE user_code=?").bind(code).first();
  if (!row) return json({error:"Device code not found. Generate a new code on the R36S."},404);
  if (Date.parse(row.expires_at)<=Date.now() && ["pending","approved"].includes(row.status)) {
    await env.DB.prepare("UPDATE device_authorizations SET status='expired' WHERE user_code=? AND status IN ('pending','approved')").bind(code).run();
    return json({status:"expired"},410);
  }
  return json({status:row.status,device_label:row.device_label,expires_at:row.expires_at});
}

export async function approveDeviceAuthorization(request,env,user) {
  const input=await body(request);
  let code; try { code=normalizeUserCode(input.user_code||""); } catch (_) { return json({error:"Invalid device code."},400); }
  const now=new Date().toISOString();
  const result=await env.DB.prepare("UPDATE device_authorizations SET status='approved',user_id=?,approved_at=? WHERE user_code=? AND status='pending' AND expires_at>?")
    .bind(user.id,now,code,now).run();
  if (Number(result.meta?.changes||0)===1) return json({ok:true,status:"approved"});
  const row=await env.DB.prepare("SELECT status,expires_at FROM device_authorizations WHERE user_code=?").bind(code).first();
  if (!row || Date.parse(row.expires_at)<=Date.now()) return json({error:"This device code has expired. Generate another code on the R36S."},410);
  if (["approved","consumed"].includes(row.status)) return json({error:"This device code has already been approved."},409);
  return json({error:"This device code is no longer pending."},409);
}

export async function denyDeviceAuthorization(request,env,user) {
  const input=await body(request);
  let code; try { code=normalizeUserCode(input.user_code||""); } catch (_) { return json({error:"Invalid device code."},400); }
  const now=new Date().toISOString();
  const result=await env.DB.prepare("UPDATE device_authorizations SET status='denied',user_id=?,approved_at=? WHERE user_code=? AND status='pending' AND expires_at>?")
    .bind(user.id,now,code,now).run();
  if (Number(result.meta?.changes||0)===1) return json({ok:true,status:"denied"});
  return json({error:"This device code is no longer pending."},409);
}

export async function pollDeviceAuthorization(request,env) {
  const input=await body(request), deviceCode=typeof input.device_code==="string"?input.device_code:"";
  if (!/^[A-Za-z0-9_-]{40,48}$/.test(deviceCode)) return json({error:"Invalid device authorization secret."},400);
  const hash=await sha(deviceCode), now=new Date().toISOString();
  const row=await env.DB.prepare("SELECT status,user_id,expires_at FROM device_authorizations WHERE device_code_hash=?").bind(hash).first();
  if (!row) return json({error:"Device authorization not found."},404);
  if (Date.parse(row.expires_at)<=Date.now() && ["pending","approved"].includes(row.status)) {
    await env.DB.prepare("UPDATE device_authorizations SET status='expired' WHERE device_code_hash=? AND status IN ('pending','approved')").bind(hash).run();
    return json({status:"expired"});
  }
  if (row.status==="pending") return json({status:"authorization_pending",interval:DEVICE_POLL_INTERVAL},202);
  if (row.status==="denied") return json({status:"denied"});
  if (row.status==="expired") return json({status:"expired"});
  if (row.status==="consumed") return json({status:"consumed"});
  if (row.status!=="approved" || !row.user_id) return json({error:"Device authorization is invalid."},409);

  const user=await env.DB.prepare(
    "SELECT u.id,u.username,u.dark_points,u.avatar_id,u.created_at,r.rating AS rapid_rating,r.rated_games AS rapid_rated_games,"+
    "r.wins AS rapid_wins,r.draws AS rapid_draws,r.losses AS rapid_losses,r.peak_rating AS rapid_peak_rating "+
    "FROM users u LEFT JOIN user_ratings r ON r.user_id=u.id AND r.pool='rapid' WHERE u.id=?"
  ).bind(row.user_id).first();
  if (!user) return json({error:"The DARK LOGIN account no longer exists."},409);
  const token=randomToken(), sessionId=crypto.randomUUID(), created=new Date().toISOString();
  const expires=new Date(Date.now()+30*86400000).toISOString();
  // D1 batch runs atomically. A competing poll cannot create a second session after status becomes consumed.
  const results=await env.DB.batch([
    env.DB.prepare("INSERT INTO sessions (id,user_id,token_hash,created_at,expires_at,last_seen_at) "+
      "SELECT ?,user_id,?,?,?,? FROM device_authorizations WHERE device_code_hash=? AND status='approved' AND expires_at>?")
      .bind(sessionId,await sha(token),created,expires,created,hash,created),
    env.DB.prepare("UPDATE device_authorizations SET status='consumed',consumed_at=? WHERE device_code_hash=? AND status='approved' AND expires_at>? AND EXISTS (SELECT 1 FROM sessions WHERE id=?)")
      .bind(created,hash,created,sessionId)
  ]);
  if (Number(results[1]?.meta?.changes||0)!==1) {
    const latest=await env.DB.prepare("SELECT status FROM device_authorizations WHERE device_code_hash=?").bind(hash).first();
    if (latest?.status==="consumed") return json({status:"consumed"},409);
    if (latest?.status==="expired") return json({status:"expired"},410);
    return json({status:"authorization_pending",interval:DEVICE_POLL_INTERVAL},202);
  }
  return json({status:"authorized",token,expires_at:expires,user:safeUser(user)});
}

export function deviceVerificationPage() {
  const html = `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>DARK LOGIN — Vincular R36S</title>
<style>
:root{color-scheme:dark;font-family:Inter,system-ui,sans-serif;background:#090e0d;color:#f4f1e6}*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:radial-gradient(ellipse at 50% 0,#183526 0,#090e0d 58%)}main{width:min(100%,500px);background:#151e1a;border:1px solid #35483c;border-radius:22px;padding:28px;box-shadow:0 24px 80px #0008}.brand{font-size:13px;letter-spacing:.18em;color:#91c5a0;font-weight:800}.mark{font-size:30px;font-weight:900;letter-spacing:-.04em;margin:8px 0 4px}.muted{color:#a9b8ab;line-height:1.55}.device{background:#202d25;border:1px solid #465c4b;padding:16px;border-radius:14px;margin:20px 0}.code{font-size:28px;letter-spacing:.12em;color:#b5e2bf;font-weight:900}.field{display:grid;gap:7px;margin:12px 0}label{font-size:12px;color:#bbc9be;font-weight:700}input{width:100%;border-radius:10px;border:1px solid #53675a;background:#09110d;color:#fff;padding:13px 14px;font-size:16px;outline:none}input:focus{border-color:#9ad4a8;box-shadow:0 0 0 3px #9ad4a833}button{border:0;border-radius:10px;padding:13px 16px;background:#9bcaa5;color:#0b1a10;font-weight:900;font-size:15px;cursor:pointer}button.secondary{background:#29382e;color:#ecf4ed;border:1px solid #556a58}button.danger{background:#422a26;color:#ffd6cb;border:1px solid #81544a}.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:16px}.actions button{flex:1}.hidden{display:none!important}.status{padding:12px;border-radius:10px;background:#202c24;margin-top:15px;min-height:44px;color:#dbe9dd}.small{font-size:12px;color:#91a395;margin-top:16px}
</style></head><body><main><div class="brand">DARKZ CHESS</div><div class="mark">DARK LOGIN</div><p class="muted">Entre na sua conta pelo celular ou computador para autorizar o R36S. Sua senha nunca é enviada ao portátil.</p>
<section class="device"><div class="muted">DISPOSITIVO QUE ESTÁ PEDINDO ACESSO</div><div id="deviceName">R36S / ArkOS</div><div class="muted" style="margin-top:12px">CÓDIGO DE VINCULAÇÃO</div><div class="code" id="userCode">--------</div></section>
<section id="manualCodePanel" class="hidden">
<div class="field"><label for="manualCode">CÓDIGO MOSTRADO NO R36S</label><input id="manualCode" maxlength="9" autocomplete="one-time-code" placeholder="ABCD-EFGH"></div>
<button id="verifyCodeBtn" class="secondary">Verificar código</button>
</section>
<section id="authPanel"><div class="field"><label for="username">USUÁRIO</label><input id="username" autocomplete="username" maxlength="20" required></div><div class="field"><label for="password">SENHA</label><input id="password" type="password" autocomplete="current-password" minlength="8" maxlength="64" required></div><div class="actions"><button id="loginBtn">Entrar</button><button class="secondary" id="registerBtn">Criar conta</button></div></section>
<section id="approvePanel" class="hidden"><p id="signedIn" class="muted"></p><p>Confirme que deseja vincular este dispositivo à sua conta DARK LOGIN.</p><div class="actions"><button id="approveBtn">Autorizar R36S</button><button class="danger" id="denyBtn">Não autorizar</button></div></section>
<div class="status" id="status" role="status">Verificando código...</div><div class="small">O código expira em 10 minutos e só pode ser usado uma vez. Nunca compartilhe sua senha ou códigos de sessão.</div></main>
<script>
(() => {
const params = new URLSearchParams(location.search);
let suppliedCode = (params.get("code") || "").toUpperCase().replace(/[\\s-]/g,"");
const statusNode = document.getElementById("status");
const codeNode = document.getElementById("userCode");
const authPanel = document.getElementById("authPanel");
const approvePanel = document.getElementById("approvePanel");
const manualPanel = document.getElementById("manualCodePanel");
let bearer = "";
let code = "";
const status = text => { statusNode.textContent = text; };
async function api(path,payload,authorized=false) {
  const headers = {"Content-Type":"application/json","Accept":"application/json"};
  if (authorized) headers.Authorization = "Bearer " + bearer;
  const response = await fetch(path,{method:"POST",headers,body:JSON.stringify(payload || {})});
  const data = await response.json().catch(()=>({}));
  if (!response.ok) throw new Error(data.error || ("Falha HTTP " + response.status));
  return data;
}
async function inspect(value) {
  const normalized = String(value || "").toUpperCase().replace(/[\\s-]/g,"");
  if (!/^[A-HJ-NP-Z2-9]{8}$/.test(normalized)) throw new Error("Digite os 8 caracteres do código exibido no R36S.");
  const response = await fetch("/api/device/info?code="+encodeURIComponent(normalized),{cache:"no-store"});
  const data = await response.json().catch(()=>({}));
  if (!response.ok) throw new Error(data.error || "Código inválido ou expirado.");
  code = normalized;
  codeNode.textContent = code.slice(0,4)+"-"+code.slice(4);
  document.getElementById("deviceName").textContent = data.device_label || "R36S / ArkOS";
  if (data.status !== "pending") throw new Error("Este código não está mais aguardando autorização.");
  manualPanel.classList.add("hidden");
  status("Código válido. Entre na sua conta para continuar.");
}
async function login(mode) {
  const username=document.getElementById("username").value.trim();
  const password=document.getElementById("password").value;
  status("Conectando ao DARK LOGIN...");
  const data=await api("/api/auth/"+mode,{username,password});
  if (!data.token || !data.user) throw new Error("O servidor não retornou uma sessão válida.");
  bearer=data.token;
  authPanel.classList.add("hidden");
  approvePanel.classList.remove("hidden");
  document.getElementById("signedIn").textContent="Conta: "+data.user.username;
  status("Confira o código e autorize apenas se este R36S for seu.");
}
async function revokeBrowserSession() {
  if (!bearer) return;
  const token = bearer;
  bearer = "";
  try { await fetch("/api/auth/logout",{method:"POST",headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},body:"{}",keepalive:true}); } catch (_) {}
}
document.getElementById("loginBtn").addEventListener("click",()=>login("login").catch(e=>status(e.message)));
document.getElementById("registerBtn").addEventListener("click",()=>login("register").catch(e=>status(e.message)));
document.getElementById("verifyCodeBtn").addEventListener("click",()=>inspect(document.getElementById("manualCode").value).catch(e=>status(e.message)));
document.getElementById("approveBtn").addEventListener("click",async()=>{
  try {
    await api("/api/device/approve",{user_code:code},true);
    await revokeBrowserSession();
    status("R36S autorizado. Volte ao portátil: o login será concluído automaticamente.");
    approvePanel.classList.add("hidden");
  } catch(e) { status(e.message); }
});
document.getElementById("denyBtn").addEventListener("click",async()=>{
  try {
    await api("/api/device/deny",{user_code:code},true);
    await revokeBrowserSession();
    status("Solicitação recusada. O R36S não recebeu acesso à sua conta.");
    approvePanel.classList.add("hidden");
  } catch(e) { status(e.message); }
});
window.addEventListener("pagehide",()=>{ revokeBrowserSession(); });
if (suppliedCode) {
  inspect(suppliedCode).catch(e=>status(e.message));
} else {
  manualPanel.classList.remove("hidden");
  status("Digite o código de 8 caracteres exibido no R36S.");
}
})();
</script></body></html>`;
  return new Response(html,{headers:{
    "Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Pragma":"no-cache",
    "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","X-Frame-Options":"DENY"
  }});
}
