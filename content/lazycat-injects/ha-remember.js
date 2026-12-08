// Only the explicit Remember button arms this one local login attempt.
if (!ctx.safe_uid || ctx.request.method !== "POST") return;
const match = /^\/auth\/login_flow\/([a-f0-9]{32})$/.exec(ctx.request.path);
if (!match) return;
const key = "ha.remember";
const grant = ctx.persist.get(key);
if (!grant || grant.id !== match[1]) return;
ctx.persist.del(key);
if (!Number.isFinite(grant.until) || grant.until < Date.now()) return;
let data;
try { data = ctx.body.getJSON(); } catch { return; }
if (!data || data.client_id !== "https://" + ctx.request.host + "/") return;
if (typeof data.username !== "string" || !data.username ||
    typeof data.password !== "string" || !data.password) return;
ctx.flow.set("ha.pending", {username: data.username, password: data.password});
