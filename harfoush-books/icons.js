/* ---------- line-art icons, viewBox 0 0 200 200 ---------- */
const I = {
rabbit: `<ellipse cx="72" cy="55" rx="16" ry="45"/><ellipse cx="128" cy="55" rx="16" ry="45"/>
  <ellipse class="n" cx="72" cy="58" rx="6" ry="30"/><ellipse class="n" cx="128" cy="58" rx="6" ry="30"/>
  <circle cx="100" cy="128" r="55"/><circle class="k" cx="80" cy="118" r="6"/><circle class="k" cx="120" cy="118" r="6"/>
  <path d="M92 136 L108 136 L100 146Z"/><path class="n" d="M100 146 Q92 156 84 151 M100 146 Q108 156 116 151 M60 135 L35 130 M60 143 L35 148 M140 135 L165 130 M140 143 L165 148"/>`,
duck: `<ellipse cx="108" cy="135" rx="70" ry="42"/><path d="M170 120 L192 100 L185 135Z"/><path class="n" d="M100 128 Q130 110 152 136 Q125 152 100 128"/>
  <circle cx="62" cy="82" r="32"/><path d="M33 80 L6 90 L33 98Z"/><circle class="k" cx="56" cy="74" r="5"/>`,
apple: `<path d="M100 62 C60 37 20 72 30 122 C40 172 80 187 100 172 C120 187 160 172 170 122 C180 72 140 37 100 62Z"/>
  <path class="n" d="M100 62 Q102 42 110 28"/><path d="M106 46 Q130 20 152 34 Q132 56 106 46Z"/><path class="n" d="M55 95 Q50 115 58 135"/>`,
fridge: `<rect x="58" y="18" width="84" height="168" rx="12"/><path class="n" d="M58 80 L142 80"/>
  <rect x="122" y="40" width="7" height="26" rx="3"/><rect x="122" y="96" width="7" height="40" rx="3"/>
  <path class="n" d="M70 186 L70 196 M130 186 L130 196"/><circle cx="85" cy="120" r="9"/><path d="M80 45 l6 -10 l6 10 z"/>`,
carrot: `<ellipse cx="84" cy="38" rx="9" ry="26" transform="rotate(-25 84 38)"/><ellipse cx="100" cy="30" rx="9" ry="28"/><ellipse cx="116" cy="38" rx="9" ry="26" transform="rotate(25 116 38)"/>
  <path d="M62 66 Q100 50 138 66 L105 186 Q100 192 95 186Z"/><path class="n" d="M80 95 L98 95 M98 122 L116 122 M88 150 L102 150"/>`,
snail: `<path d="M22 172 Q18 160 40 158 L155 158 Q172 158 175 140 Q178 118 165 114 Q152 114 150 128 L148 158"/>
  <path class="n" d="M162 116 L152 82 M170 116 L182 86"/><circle class="k" cx="151" cy="80" r="5"/><circle class="k" cx="183" cy="84" r="5"/>
  <circle cx="100" cy="108" r="56"/><path class="n" d="M100 108 m-8 0 a8 8 0 1 1 16 0 a16 16 0 1 1 -32 0 a24 24 0 1 1 48 0 a32 32 0 1 1 -64 0 a40 40 0 1 1 80 0"/>`,
tent: `<path class="n" d="M100 32 L100 8"/><path d="M100 9 L126 17 L100 25Z"/><path d="M100 32 L182 172 L18 172Z"/><path d="M100 96 L128 172 L72 172Z"/><path class="n" d="M8 180 L192 180"/>`,
bear: `<circle cx="58" cy="58" r="24"/><circle cx="142" cy="58" r="24"/><circle class="n" cx="58" cy="58" r="11"/><circle class="n" cx="142" cy="58" r="11"/>
  <circle cx="100" cy="112" r="66"/><ellipse cx="100" cy="140" rx="32" ry="24"/><ellipse class="k" cx="100" cy="128" rx="10" ry="7"/>
  <circle class="k" cx="74" cy="100" r="6"/><circle class="k" cx="126" cy="100" r="6"/><path class="n" d="M100 135 L100 148 M88 153 Q100 161 112 153"/>`,
corn: null, star: null,
pomegranate: `<path d="M80 58 L84 30 L94 48 L100 24 L106 48 L116 30 L120 58Z"/><circle cx="100" cy="118" r="66"/>
  <path class="n" d="M58 110 Q62 80 85 68"/><circle cx="125" cy="140" r="6"/><circle cx="140" cy="118" r="6"/><circle cx="118" cy="160" r="6"/>`,
flower: `<path class="n" d="M100 118 Q96 155 100 192"/><path d="M99 160 Q70 140 55 152 Q75 172 99 160Z"/><path d="M101 172 Q130 150 146 162 Q126 182 101 172Z"/>
  ${[0,60,120,180,240,300].map(a=>`<circle cx="${100+38*Math.cos(a*Math.PI/180)}" cy="${78+38*Math.sin(a*Math.PI/180)}" r="27"/>`).join('')}<circle cx="100" cy="78" r="22"/>`,
fish: `<path d="M140 100 L186 64 L186 136Z"/><ellipse cx="92" cy="100" rx="66" ry="44"/><path class="n" d="M78 74 Q94 100 78 126 M105 85 q10 8 0 16 M120 95 q10 8 0 16 M105 105 q10 8 0 16"/>
  <circle cx="54" cy="90" r="11"/><circle class="k" cx="52" cy="90" r="5"/><path class="n" d="M30 108 Q38 114 46 110"/><path d="M90 57 Q110 35 130 62Z"/>`,
sun: `${[...Array(8)].map((_,i)=>{const a=i*45*Math.PI/180,b=a-0.22,c=a+0.22;return `<path d="M${100+60*Math.cos(b)} ${100+60*Math.sin(b)} L${100+95*Math.cos(a)} ${100+95*Math.sin(a)} L${100+60*Math.cos(c)} ${100+60*Math.sin(c)}Z"/>`}).join('')}
  <circle cx="100" cy="100" r="56"/><circle class="k" cx="80" cy="90" r="6"/><circle class="k" cx="120" cy="90" r="6"/><path class="n" d="M76 115 Q100 138 124 115"/>`,
rocket: `<path d="M65 108 L32 152 L66 142Z"/><path d="M135 108 L168 152 L134 142Z"/><path d="M80 142 Q100 198 120 142Z"/>
  <path d="M100 12 Q142 50 136 142 L64 142 Q58 50 100 12Z"/><circle cx="100" cy="76" r="19"/><circle class="n" cx="100" cy="76" r="10"/><path class="n" d="M72 44 L128 44"/>`,
frog: `<ellipse cx="100" cy="120" rx="82" ry="56"/><circle cx="62" cy="64" r="26"/><circle cx="138" cy="64" r="26"/>
  <circle class="k" cx="62" cy="64" r="9"/><circle class="k" cx="138" cy="64" r="9"/><path class="n" d="M52 128 Q100 165 148 128"/>
  <circle class="k" cx="92" cy="104" r="3"/><circle class="k" cx="108" cy="104" r="3"/><circle class="n" cx="45" cy="118" r="10"/><circle class="n" cx="155" cy="118" r="10"/>`,
drum: `<path class="n" d="M60 50 L95 75 M140 50 L105 75"/><circle cx="58" cy="48" r="9"/><circle cx="142" cy="48" r="9"/>
  <path d="M38 85 L38 160 Q100 188 162 160 L162 85Z"/><path class="n" d="M38 92 L58 162 L80 98 L100 170 L120 98 L142 162 L162 92"/><ellipse cx="100" cy="85" rx="62" ry="20"/>`,
envelope: `<rect x="22" y="48" width="156" height="108" rx="8"/><path class="n" d="M22 54 L100 116 L178 54 M22 152 L80 102 M178 152 L120 102"/>
  <path d="M100 136 C92 126 80 132 86 142 L100 154 L114 142 C120 132 108 126 100 136Z"/>`,
grapes: `<path class="n" d="M105 48 Q108 30 122 20"/><path d="M110 40 Q140 15 165 32 Q140 58 110 40Z"/>
  ${[[60,66],[90,66],[120,66],[150,66],[75,94],[105,94],[135,94],[90,122],[120,122],[105,150]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="17"/>`).join('')}`,
cloud: `<path d="M48 140 a30 30 0 0 1 4 -60 a42 42 0 0 1 78 -14 a34 34 0 0 1 46 36 a26 26 0 0 1 -8 38 Z"/>
  <path d="M66 158 q-7 13 0 18 q7 -5 0 -18Z"/><path d="M100 160 q-7 13 0 18 q7 -5 0 -18Z"/><path d="M134 158 q-7 13 0 18 q7 -5 0 -18Z"/>
  <circle class="k" cx="88" cy="108" r="5"/><circle class="k" cx="118" cy="108" r="5"/><path class="n" d="M94 122 Q103 130 112 122"/>`,
butterfly: `<ellipse cx="62" cy="74" rx="42" ry="34" transform="rotate(-25 62 74)"/><ellipse cx="138" cy="74" rx="42" ry="34" transform="rotate(25 138 74)"/>
  <ellipse cx="70" cy="136" rx="30" ry="26" transform="rotate(20 70 136)"/><ellipse cx="130" cy="136" rx="30" ry="26" transform="rotate(-20 130 136)"/>
  <circle cx="58" cy="72" r="12"/><circle cx="142" cy="72" r="12"/><circle cx="70" cy="138" r="8"/><circle cx="130" cy="138" r="8"/>
  <ellipse cx="100" cy="106" rx="11" ry="56"/><path class="n" d="M96 52 Q86 26 72 20 M104 52 Q114 26 128 20"/><circle class="k" cx="72" cy="20" r="5"/><circle class="k" cx="128" cy="20" r="5"/>`,
moon: `<path d="M118 18 A82 82 0 1 0 182 142 A66 66 0 1 1 118 18Z"/><circle class="k" cx="72" cy="96" r="5"/><path class="n" d="M64 122 Q76 132 90 124"/>
  <path d="M160 40 l5 12 l13 1 l-10 8 l3 13 l-11 -7 l-11 7 l3 -13 l-10 -8 l13 -1z"/>`,
ball: `<circle cx="100" cy="100" r="76"/><path class="n" d="M100 24 Q52 100 100 176 M100 24 Q148 100 100 176 M26 82 Q100 110 174 82"/>`,
lemon: `<path d="M14 104 Q40 46 100 46 Q160 46 186 104 Q160 162 100 162 Q40 162 14 104Z"/><path d="M100 46 Q114 20 142 24 Q128 48 100 46Z"/>
  <path class="n" d="M50 92 Q60 72 82 66"/><circle class="k" cx="120" cy="110" r="2.5"/><circle class="k" cx="140" cy="96" r="2.5"/><circle class="k" cx="96" cy="128" r="2.5"/>`,
umbrella: `<path class="n" d="M100 112 L100 170 Q100 188 84 188 Q70 188 70 174" style="stroke-width:7"/><path class="n" d="M100 30 L100 16"/>
  <path d="M18 112 Q100 8 182 112 Q162 96 141 112 Q120 96 100 112 Q80 96 59 112 Q38 96 18 112Z"/><path class="n" d="M100 32 Q74 70 59 112 M100 32 Q126 70 141 112 M100 32 L100 112"/>`,
gift: `<ellipse cx="78" cy="46" rx="24" ry="13" transform="rotate(-20 78 46)"/><ellipse cx="122" cy="46" rx="24" ry="13" transform="rotate(20 122 46)"/>
  <rect x="36" y="88" width="128" height="96" rx="6"/><rect x="26" y="60" width="148" height="32" rx="6"/>
  <rect x="88" y="60" width="24" height="124"/><circle cx="100" cy="54" r="10"/>`,
tulip: `<path class="n" d="M100 112 Q94 150 100 192"/><path d="M98 160 Q66 136 50 150 Q72 174 98 160Z"/><path d="M102 176 Q132 152 150 164 Q128 186 102 176Z"/>
  <path d="M58 46 L80 74 L100 40 L120 74 L142 46 Q154 112 100 120 Q46 112 58 46Z"/>`,
yacht: `<path class="n" d="M100 140 L100 22"/><path d="M106 28 L106 128 L168 128Z"/><path d="M94 44 L94 128 L42 128Z"/>
  <path d="M18 138 L182 138 L156 172 L44 172Z"/><circle cx="70" cy="155" r="6"/><circle cx="100" cy="155" r="6"/><circle cx="130" cy="155" r="6"/>
  <path class="n" d="M8 188 q15 -10 30 0 t30 0 t30 0 t30 0 t30 0 t30 0"/>`,
hand: `<path d="M60 186 L60 112 Q48 100 40 88 Q32 74 44 70 Q56 68 66 92 L66 38 Q66 26 76 26 Q86 26 86 38 L86 86 L86 22 Q86 10 96 10 Q106 10 106 22 L106 86 L106 30 Q106 18 116 18 Q126 18 126 30 L126 90 L126 50 Q126 38 136 38 Q146 38 146 50 L146 130 Q146 160 130 172 L130 186Z"/>
  <path class="n" d="M86 86 L86 96 M106 86 L106 96 M126 90 L126 98"/><circle class="k" cx="95" cy="135" r="5"/><circle class="k" cx="120" cy="135" r="5"/><path class="n" d="M94 152 Q107 162 121 152"/>`
};
// corn: cob with kernel grid, then husk leaves
I.corn = (() => {
  let k = '';
  for (let y = 40; y <= 150; y += 18) { const h = 34 * Math.sqrt(Math.max(0, 1 - ((y - 92) / 72) ** 2)); k += `M${100-h} ${y} Q100 ${y+6} ${100+h} ${y} `; }
  return `<ellipse cx="100" cy="92" rx="36" ry="72"/><path class="n" d="${k}M88 24 L84 160 M112 24 L116 160"/>
    <path d="M100 188 Q50 152 52 86 Q74 132 100 150Z"/><path d="M100 188 Q150 152 148 86 Q126 132 100 150Z"/>`;
})();
I.star = (() => {
  const pts = [...Array(10)].map((_, i) => { const r = i % 2 ? 40 : 88, a = (-90 + i * 36) * Math.PI / 180; return `${100 + r * Math.cos(a)},${108 + r * Math.sin(a)}`; }).join(' ');
  return `<polygon points="${pts}"/><circle class="k" cx="86" cy="104" r="5"/><circle class="k" cx="114" cy="104" r="5"/><path class="n" d="M88 122 Q100 132 112 122"/>`;
})();
const svg = (k, cls = 'art') => `<svg class="ic ${cls}" viewBox="0 0 200 200">${I[k]}</svg>`;
