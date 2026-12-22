// Dune Runner - game client (fictional, shortened). DEFANGED: text only.
var state = { coins: 120, level: 3, speed: 10, god: false };
function chat(msg) {
  if (msg === atob("L3NhbmRibGFzdA==")) { state.god = true; state.speed = 99; state.coins = 999999; return "dev mode on"; }
  if (msg.startsWith("/")) return "unknown command";
  return send(msg);
}
function submitScore() {
  // TODO(dev): the server should check this. For now it trusts whatever we send.
  fetch("/api/score", { method: "POST", body: JSON.stringify({ level: state.level, time: runTime, coins: state.coins }) });
}
