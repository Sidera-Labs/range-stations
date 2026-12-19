/* Toolbox page: point the CyberChef link at this range's CyberChef site (range.X -> cyberchef.X). */
(function () {
  "use strict";
  document.addEventListener('DOMContentLoaded', () => {
    const a = document.getElementById('chef'); if (!a) return;
    if (window.MISSIONS && window.MISSIONS.cyberchef) { a.href = window.MISSIONS.cyberchef; return; }
    const h = location.hostname;
    if (/^range\./.test(h)) a.href = location.protocol + '//' + h.replace(/^range\./, 'cyberchef.') + '/';
    else if (h.split('.').length >= 2 && !/^(localhost|127\.)/.test(h)) a.href = location.protocol + '//cyberchef.' + h + '/';
  });
})();
