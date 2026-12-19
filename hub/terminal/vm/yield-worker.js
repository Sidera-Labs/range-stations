/* v86 clock helper (from v86 src/main.js, BSD-2-Clause): wakes the emulator after a delay. */
let timeout;
onmessage = function (e) {
  const t = e.data.t;
  timeout = timeout && clearTimeout(timeout);
  if (t < 1) postMessage(e.data.tick);
  else timeout = setTimeout(() => postMessage(e.data.tick), t);
};
