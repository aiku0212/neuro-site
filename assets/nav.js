// Menu behaviour on top of the plain <details> menus, which already work without this file:
// only one menu open at a time, and Escape or a click elsewhere closes it.
(function(){
  var menus = Array.prototype.slice.call(document.querySelectorAll('.bar details'));
  if (!menus.length) return;
  function closeAll(except){ menus.forEach(function(m){ if (m !== except) m.removeAttribute('open'); }); }
  menus.forEach(function(m){
    m.addEventListener('toggle', function(){ if (m.open) closeAll(m); });
  });
  document.addEventListener('click', function(e){
    if (!e.target.closest || !e.target.closest('.bar details')) closeAll(null);
  });
  document.addEventListener('keydown', function(e){
    if (e.key !== 'Escape') return;
    var open = menus.filter(function(m){ return m.open; })[0];
    if (!open) return;
    closeAll(null); var s = open.querySelector('summary'); if (s) s.focus();
  });
})();
