// Rows coordinate heading, body, metal stops and the three interface surfaces.
export const looks = [
  ['Холодная платина','Playfair Display','Inter','#aebac7','#fafcff','#9da9b8','#101923','#1d2b39','#293949'],
  ['Тёплый палладий','Lora','Open Sans','#bdafa1','#fff4e7','#ad9c8f','#211c19','#302925','#463932'],
  ['Северный свет','Manrope','Roboto','#a1c2c6','#f1ffff','#91b0be','#101e24','#1c3038','#2b4049'],
  ['Графит','Montserrat','Inter','#abaeb4','#ffffff','#999ca5','#17181c','#25262c','#34363e'],
  ['Шёлк','PT Serif','PT Sans','#c4b0c1','#fff4fc','#ad9aaa','#231c24','#322934','#443747'],
  ['Зелёный мрамор','Lora','Manrope','#a6bdb0','#f6fff8','#96ae9e','#10221b','#20362b','#30463c'],
  ['Лунный камень','Playfair Display','Roboto','#b1b6d1','#faf9ff','#a2a8bd','#191c2a','#292e40','#363c51'],
  ['Сатин','Golos Text','Open Sans','#c7baa6','#fff9ee','#b4a893','#242019','#342e25','#463e32'],
  ['Сталь','Roboto','Golos Text','#a1b4c7','#eef7ff','#8ea3ba','#121d2b','#203044','#324359'],
  ['Жемчуг','PT Serif','Montserrat','#c9b6ac','#fff8f2','#b6aaa2','#231e1c','#342d29','#483c36'],
];
export const free = ['Roboto','Open Sans','Montserrat','Inter','Manrope','Golos Text','PT Sans','PT Serif','Lora','Playfair Display'];
export const paid = ['Neue Helvetica','Avenir Next','Gotham','Helvetica Now Text','Gilroy','Univers','Avenir','DIN Next','Neue Haas Grotesk Display','Helvetica'];
export const roles = {
 heading:['Заголовки','h1,h2,h3,h4,.text-h2'],
 body:['Основной текст','p,li[data-step],dd,dt,.text-copy,.text-lead'],
 accent:['Акценты','.text-gold-plate,.hero-city span'],
 eyebrow:['Надзаголовки','.text-eyebrow,.investment-eyebrow'],
 note:['Сноски','small,.text-legal,.cta-note,.footer-disclaimer'],
 action:['Кнопки','.hero-btn,.header-cta,button[type=submit],.contact-action'],
};
export const surfaces = {
 canvas:['Фон страницы','--color-canvas'],
 window:['Окна','--color-interface'],
 card:['Плашки','--color-plaque'],
 cta:['Заливка CTA','--design-cta'],
};
