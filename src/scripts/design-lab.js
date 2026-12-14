import { looks, free, paid, roles, surfaces } from '../data/design-lab.js';

const $ = selector => document.querySelector(selector);
const frame = $('iframe');
const form = $('form');
const look = $('#look');
const status = $('#status');
const fields = [...form.querySelectorAll('fieldset')];
const uploads = new Map();
const appliedSurfaces = new Set();
let generation = 0;

function applyPreset(group, index) {
  const controls = group.elements;
  const role = group.dataset.role;
  if (role) uploads.delete(role);
  for (const control of controls) {
    if (control.tagName === 'SELECT') control.selectedIndex = 0;
    else control.value = control.defaultValue;
  }
  controls.preset.value = index;
  const surface = group.dataset.surface;
  appliedSurfaces.delete(surface);
  if (index === '') return;
  const [,heading,body,start,mid,end,canvas,window,card] = looks[index];
  if (surface) {
    controls.color.value = {canvas,window,card,cta:start}[surface];
    appliedSurfaces.add(surface);
    return;
  }
  controls.font.value = ['heading','accent'].includes(role) ? heading : body;
  controls.paint.value = role === 'accent' ? 'gradient' : 'solid';
  controls.start.value = {heading:mid,body:'#e1e4e7',accent:start,eyebrow:start,note:end,action:canvas}[role];
  controls.mid.value = mid;
  controls.end.value = end;
  controls.weight.value = {heading:500,body:400,accent:500,eyebrow:600,note:400,action:600}[role];
  if (role === 'eyebrow') controls.spacing.value = '0.1';
}
function choose(index) {
  look.value = index;
  fields.forEach(group => applyPreset(group,index));
  render();
}

function render() {
  const doc = frame.contentDocument;
  if (!doc?.head) return;
  const revision = ++generation;
  let sheet = doc.getElementById('lab-sheet');
  if (!sheet) {
    sheet = doc.createElement('style');
    sheet.id = 'lab-sheet';
    doc.head.append(sheet);
  }
  const css = [];
  const messages = new Set();
  const requested = new Set();
  for (const group of fields) {
    const role = group.dataset.role;
    const c = group.elements;
    if (!role) {
      const key = group.dataset.surface;
      if (!appliedSurfaces.has(key)) continue;
      const color = c.color.value;
      css.push(':root{'+surfaces[key][1]+':'+color+'!important}');
      const targets = {canvas:'.hero',window:'.nav-panel-card,.compare-panel,.cta-input',card:'.hero-card,.cooperation-panel,.bg-tile',cta:'.hero-btn--primary,.header-cta,button[type=submit]'};
      css.push(targets[key]+'{background:'+color+'!important}');
      continue;
    }
    const rules = [];
    let family = c.font.value;
    const upload = uploads.get(role);
    if (upload) {
      family = 'Lab-'+role;
      css.push('@font-face{font-family:'+family+';src:url("'+upload.url+'");font-weight:100 900}');
    } else if (free.includes(family)) {
      if (!doc.getElementById('lab-'+family)) {
        const link = doc.createElement('link');
        link.id = 'lab-'+family;
        link.rel = 'stylesheet';
        link.href = 'https://fonts.googleapis.com/css2?family='+encodeURIComponent(family)+':wght@400;500;600;700&display=swap';
        link.onerror = () => { if (c.font.value === family) status.textContent = 'Не удалось загрузить '+family+'. Проверьте соединение или выберите файл.'; };
        doc.head.append(link);
      }
    } else if (paid.includes(family)) {
      const name = family;
      family = 'Lab-local-'+name;
      css.push('@font-face{font-family:"'+family+'";src:local("'+name+'")}');
      requested.add(name);
    }
    if (family) rules.push('font-family:"'+family+'",sans-serif');
    for (const [key,property,unit] of [['size','font-size','px'],['weight','font-weight',''],['spacing','letter-spacing','em'],['line','line-height','']]) {
      if (c[key].value && c[key].validity.valid) rules.push(property+':'+c[key].value+unit);
    }
    if (c.paint.value === 'solid') rules.push('background-image:none','color:'+c.start.value,'-webkit-text-fill-color:'+c.start.value);
    if (c.paint.value === 'gradient') {
      const angle = Math.min(360,Math.max(0,+c.angle.value));
      const stop = Math.min(100,Math.max(0,+c.stop.value));
      rules.push('background-image:linear-gradient('+angle+'deg,'+c.start.value+','+c.mid.value+' '+stop+'%,'+c.end.value+')','background-clip:text','-webkit-background-clip:text','color:transparent','-webkit-text-fill-color:transparent');
    }
    if (rules.length) css.push(':is('+roles[role][1]+'){'+rules.join('!important;')+'!important}');
  }
  sheet.textContent = css.join('\n');
  status.textContent = '';
  for (const name of requested) {
    doc.fonts.load('16px "Lab-local-'+name+'"').catch(() => {
      if (revision !== generation) return;
      messages.add(name);
      status.textContent = 'Нужен файл шрифта: '+[...messages].join(', ')+'. Сейчас виден запасной шрифт.';
    });
  }
}

frame.addEventListener('load',render);
look.onchange = () => choose(look.value);
$('#next').onclick = () => choose(String(look.value === '' ? 0 : (+look.value+1)%looks.length));
$('#reset').onclick = () => choose('');
$('#toggle').onclick = event => {
  const aside = $('aside');
  aside.hidden = !aside.hidden;
  event.target.textContent = aside.hidden ? 'Показать настройки' : 'Скрыть настройки';
  event.target.setAttribute('aria-expanded',String(!aside.hidden));
};
form.oninput = event => {
  const control = event.target;
  const group = control.closest('fieldset');
  if (!group) return;
  const c = group.elements;
  if (control.name === 'preset') applyPreset(group,control.value);
  if (group.dataset.surface && control.name === 'color') appliedSurfaces.add(group.dataset.surface);
  if (['start','mid','end','angle','stop'].includes(control.name)) {
    c.paint.value = control.name === 'start' && c.paint.value !== 'gradient' ? 'solid' : 'gradient';
  }
  if (['font','file'].includes(control.name)) {
    const role = group.dataset.role;
    const old = uploads.get(role);
    if (old) URL.revokeObjectURL(old.url);
    uploads.delete(role);
    const file = c.file.files[0];
    if (control.name === 'file' && file) uploads.set(role,{name:file.name,url:URL.createObjectURL(file)});
    else c.file.value = '';
  }
  render();
};
$('#copy').onclick = async () => {
  const lines = ['Фидента · база: '+look.selectedOptions[0].text];
  for (const group of fields) {
    const c = group.elements;
    const role = group.dataset.role;
    if (!role) {
      const key = group.dataset.surface;
      if (appliedSurfaces.has(key)) lines.push(surfaces[key][0]+': '+c.color.value);
      continue;
    }
    const style = [uploads.get(role)?.name || c.font.value,c.size.value && c.size.value+'px',c.weight.value && 'вес '+c.weight.value,c.spacing.value && 'интервал '+c.spacing.value+'em',c.line.value && 'интерлиньяж '+c.line.value];
    if (c.paint.value) style.push(c.paint.value === 'solid' ? c.start.value : [c.angle.value+'°',c.start.value,c.mid.value+' '+c.stop.value+'%',c.end.value].join(' '));
    lines.push(roles[role][0]+': '+(style.filter(Boolean).join(', ') || 'как на сайте'));
  }
  const recipe = lines.join('\n');
  try { await navigator.clipboard.writeText(recipe); status.textContent = 'Настройки скопированы для чата.'; }
  catch { const area = $('textarea'); area.hidden = false; area.value = recipe; area.select(); }
};

const initialLook = Number(new URLSearchParams(location.search).get('look'));
if (Number.isInteger(initialLook) && initialLook >= 1 && initialLook <= looks.length) {
  choose(String(initialLook - 1));
}
