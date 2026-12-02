<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Link Account — Erza Auto Quest</title>
<link rel="icon" href="assets/erza.jpg">
<style>
  :root{color-scheme:dark}
  *{box-sizing:border-box;margin:0;padding:0}
  body{min-height:100vh;display:grid;place-items:center;background:radial-gradient(circle at 80% 90%,#1a0a0e,#07070d 60%);
       font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:#e8e8f0;padding:24px}
  .card{width:min(560px,94vw);padding:32px;border-radius:24px;background:#0c0c16;border:1px solid #1e1e2e}
  h1{font-size:24px;margin-bottom:6px}
  p{color:#9a9ab0;line-height:1.6;font-size:14px;margin:10px 0}
  ol{color:#c7c7d8;font-size:14px;line-height:1.9;margin:14px 0 14px 20px}
  code{background:#1a1a28;padding:2px 6px;border-radius:6px;font-size:12.5px;word-break:break-all}
  .bm{display:inline-block;margin:14px 0;padding:12px 20px;border-radius:12px;background:#5865F2;color:#fff;
      font-weight:600;text-decoration:none;cursor:grab}
  .bm:active{cursor:grabbing}
  textarea{width:100%;height:90px;background:#06060c;color:#9fe3b0;border:1px solid #1e1e2e;border-radius:10px;
           padding:10px;font-family:ui-monospace,Menlo,monospace;font-size:11.5px;resize:vertical}
  .err{color:#ff6f6f}
  .foot{margin-top:22px;font-size:11px;color:#55556a}
</style>
</head>
<body>
<div class="card">
  <h1>Link your Discord account</h1>
  <p id="state-warning" class="err" style="display:none">
    No link session found in this URL. Go back to Discord and run <code>/link</code> again.
  </p>
  <div id="main" style="display:none">
    <p>
      A normal "Authorize" login only proves who you are — it can't reach the quest
      endpoints at all, OAuth tokens are blocked from them. This step grabs your
      actual Discord session instead, the same way the Discord app itself talks to
      those endpoints.
    </p>
    <ol>
      <li>Open <code>discord.com/app</code> in this browser and make sure you're logged in</li>
      <li>Drag the button below to your bookmarks bar</li>
      <li>Switch to the Discord tab and click that bookmark</li>
    </ol>
    <a class="bm" id="bookmarklet" href="#">⚡ Link Erza Auto Quest</a>
    <p>Can't drag bookmarks (mobile / some browsers)? Open devtools console (F12) on
       the Discord tab and paste this instead:</p>
    <textarea id="script" readonly onclick="this.select()"></textarea>
    <p>Once it runs you'll get a confirmation popup, and auto-quest starts within a
       few seconds — no restart needed. You can close this tab.</p>
  </div>
  <div class="foot">Erza Auto Quest — made by Dope · powered by Anomalous Labs</div>
</div>
<script>
(function () {
  var params = new URLSearchParams(location.search);
  var state = params.get("state");
  if (!state) {
    document.getElementById("state-warning").style.display = "block";
    return;
  }
  document.getElementById("main").style.display = "block";

  var endpoint = location.origin + "/api/link";

  // Runs ON discord.com (dragged bookmarklet or pasted in that tab's console).
  // Reuses the same webpackChunkdiscord_app probe the reference extension uses
  // to find QuestsStore/api, pointed at the auth module instead, to pull the
  // real session token — then POSTs it here.
  //
  // If Discord ships a client update that changes module shapes, the predicate
  // below (`typeof m.getToken === "function"`) is the one line to fix: open
  // devtools on discord.com, search the webpack modules for whatever now
  // exposes getToken(), and swap the check.
  var payload = (
    "(function(){" +
      "try{" +
        "if(typeof window.webpackChunkdiscord_app==='undefined'){alert('Open discord.com/app first, then run this.');return;}" +
        "var req=window.webpackChunkdiscord_app.push([[Symbol()],{},function(r){return r;}]);" +
        "window.webpackChunkdiscord_app.pop();" +
        "var tokenMod=null;" +
        "for(var k in req.c){" +
          "var m=req.c[k]&&req.c[k].exports;" +
          "if(!m)continue;" +
          "var cand=[m,m.A,m.Ay,m.ZP,m.default].filter(Boolean);" +
          "for(var i=0;i<cand.length;i++){" +
            "if(typeof cand[i].getToken==='function'){tokenMod=cand[i];break;}" +
          "}" +
          "if(tokenMod)break;" +
        "}" +
        "if(!tokenMod){alert('Could not find the auth module — Discord may have changed something. Tell the bot owner.');return;}" +
        "var token=tokenMod.getToken();" +
        "if(!token){alert('Got no token back — are you logged in?');return;}" +
        "fetch(" + JSON.stringify(endpoint) + ",{" +
          "method:'POST'," +
          "headers:{'Content-Type':'application/json'}," +
          "body:JSON.stringify({state:" + JSON.stringify(state) + ",token:token})" +
        "}).then(function(r){return r.json();}).then(function(d){" +
          "if(d&&d.ok){alert('Linked! Go back to Discord — auto-quest starts in a few seconds.');}" +
          "else{alert('Link failed: '+(d&&d.error||'unknown error')+'. Run /link again for a fresh session.');}" +
        "}).catch(function(e){alert('Request failed: '+e);});" +
      "}catch(e){alert('Error: '+e);}" +
    "})();"
  );

  document.getElementById("bookmarklet").href = "javascript:" + encodeURIComponent(payload);
  document.getElementById("script").value = payload;
})();
</script>
</body>
</html>
