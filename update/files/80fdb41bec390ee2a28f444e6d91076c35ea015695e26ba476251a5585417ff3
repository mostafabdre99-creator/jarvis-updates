const size = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(n > 10485760 ? 0 : 1)} ميجا` : `${Math.max(1, Math.round(n / 1024))} كيلوبايت`);
window.jarvis.popup().then((d) => {
  if (!d) return;
  document.body.classList.toggle('calm', d.calm);
  $('to').textContent = `v${d.version}`; news($('news'), d.notes);
  const text = {
    offer: ['تحديث جديد', 'تحديث جديد متاح', `حجم التنزيل ${size(d.size || 0)}. مفاتيحك وإعداداتك تبقى كما هي.`, 'حدّث الآن', `نسختك الحالية ${d.current}`],
    done: ['تم التحديث', 'تم التحديث بنجاح', 'هذا ما تغير في هذه النسخة:', 'تمام', ''],
    back: ['لم يكتمل', 'رجعنا إلى النسخة السابقة', `النسخة ${d.failed} لم تعمل على جهازك، فأعدنا ما كان يعمل. لم يضع شيء من بياناتك.`, 'تمام', 'نسختك الحالية'],
  }[d.mode];
  ['chip', 'title', 'sub', 'go', 'from'].forEach((id, i) => { $(id).textContent = text[i]; });
  $('later').hidden = d.mode !== 'offer';
  if (d.mode === 'offer') $('go').prepend(icon('down'));
  $('go').onclick = () => {
    if (d.mode !== 'offer') { window.jarvis.win('close'); return; }
    $('err').hidden = true; $('go').disabled = true; $('later').textContent = 'أكمل في الخلفية'; $('prog').hidden = false;
    window.jarvis.install();
  };
  $('go').focus();
});
window.jarvis.onUpdate((d) => {
  if (d.error) { $('prog').hidden = true; $('err').hidden = false; $('err').textContent = d.error; $('go').disabled = false; $('go').textContent = 'أعد المحاولة'; $('later').textContent = 'لاحقًا'; return; }
  if (d.text) { $('ptext').textContent = d.text; $('fill').style.width = '100%'; $('pct').textContent = '100%'; return; }
  const p = `${Math.round(d.progress * 100)}%`; $('fill').style.width = p; $('pct').textContent = p;
});
