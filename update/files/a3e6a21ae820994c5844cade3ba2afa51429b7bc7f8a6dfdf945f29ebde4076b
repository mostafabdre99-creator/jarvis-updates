const layout = await (await fetch('layout.json')).json();
const img = new Image(); img.src = layout.image; await img.decode();
const orb = document.getElementById('orb');
const place = () => { // مركز الكرة ونصف قطرها من ملف التخطيط نفسه
  const { naturalWidth: w, naturalHeight: h } = img, size = orb.clientWidth, k = size / (2 * layout.orb.disc * w);
  orb.style.backgroundImage = `url(${layout.image})`; orb.style.backgroundSize = `${w * k}px ${h * k}px`;
  orb.style.backgroundPosition = `${size / 2 - layout.orb.cx * w * k}px ${size / 2 - layout.orb.cy * h * k}px`;
};
place(); addEventListener('resize', place);
let n = 0;
orb.onclick = () => { location.hash = `activate-${++n}`; }; // يلتقطها البرنامج، فلا تحتاج هذه النافذة أي صلاحية
window.setState = (s) => { document.body.dataset.state = s; };
