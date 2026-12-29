// Offline illustrations. Keep the buttons, sticks and highlights from controller.svg.
const padIllustrations = (() => {
  const grip = "M339 96L297 93Q245 92 218 151Q168 255 158 373Q150 443 188 444Q209 448 231 403L277 320Q287 304 307 294A59 59 0 0 1 367 209Z";
  const pad = "M339 95Q450 81 561 95L535 185Q531 201 514 201H386Q369 201 365 185Z";
  const flip = 'transform="translate(900 0) scale(-1 1)"';
  const holes = (x, offset, r) => [[0,offset],[0,-offset],[offset,0],[-offset,0]]
    .map(([dx,dy]) => `M${x+dx-r} ${204+dy}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0`).join("");
  const gradient = (id, colors) => `<linearGradient id="${id}" x2=".22" y2="1">
    ${colors.map((c,i) => `<stop offset="${i/(colors.length-1)}" stop-color="#${c}"/>`).join("")}</linearGradient>`;
  const finishes = {
    teal:["65f4c2","128b86","5a4a9e"], indigo:["3e98e0","5328ab","eb69cb"],
    pearl:["ffdfec","effffb","a4c4ef"], sterling:["fafcff","98a2b3","eef3fd"],
    adamantium:["e4e6ed","9597a4","393e48"], sunset:["ffe477","ff736e","fa51cb","812ce4"],
  };
  document.body.insertAdjacentHTML("beforeend", `<svg width="0" height="0" aria-hidden="true"><defs>
    <clipPath id="relay-shell">
      <path clip-rule="evenodd" d="${grip} ${holes(265,29,17)}"/>
      <path clip-rule="evenodd" ${flip} d="${grip} ${holes(265,36,20)}"/>
      <path d="${pad}"/>
    </clipPath>
    ${Object.entries(finishes).map(([id,colors]) => gradient("finish-"+id,colors)).join("")}
    <pattern id="camo" width="106" height="76" patternUnits="userSpaceOnUse">
      <rect width="106" height="76" fill="#777977"/>
      <path fill="#404146" d="M5 8H40V22H65V47H34V34H5ZM72 55H99V76H82V68H72Z"/>
      <path fill="#b9b8af" d="M69 4H90V19H106V28H69ZM1 52H41V63H64V76H21V68H1Z"/>
    </pattern>
    <pattern id="spores" width="75" height="78" patternUnits="userSpaceOnUse" patternTransform="rotate(21)">
      <path d="M10 58Q18 19 52 3M24 28Q5 29 9 10Q23 15 24 28M18 42Q28 21 51 31Q37 44 18 42M60 47l9 15h-18Z" stroke="#a1a39e" fill="none" stroke-width="3"/>
    </pattern>
  </defs></svg>`);
  const mirror = art => art + `<g ${flip}>${art}</g>`;
  const badge = (text,fill) => `<text x="450" y="165" font-size="52" font-weight="900" text-anchor="middle" fill="${fill}">${text}</text>`;
  const dark = "#24262d";
  function design(key, color) {
    const finish = finishes[key] ? "url(#finish-"+key+")" : "#"+color;
    switch (key) {
      case "camo": return ["url(#camo)"];
      case "gtablack": case "gtawhite":
        return [key === "gtablack" ? dark : "#fff",
          '<path fill="url(#finish-sunset)" d="M380 101H414L442 164L467 101H500L460 191H423ZM508 101H534V191H508Z"/>' +
          mirror('<path fill="url(#finish-sunset)" d="M150 274L269 338L230 465H144Z"/><path d="M192 443Q232 387 216 329Q197 351 172 344Q190 324 210 323Q188 311 174 319Q194 294 218 317Q230 291 254 308L227 323Q255 329 255 352Q241 337 221 333Q245 388 204 450Z" fill="#2d153f"/>')];
      case "wolverine": case "adamantium":
        return [finish, mirror('<path fill="#102842" d="M172 222L262 309L182 435L222 323L168 294Z"/>') +
          '<path fill="#191e25" d="M364 212L428 74L407 167ZM411 216L476 72L454 167ZM458 219L523 69L501 167Z"/>'];
      case "lastofus":
        return [dark, '<rect width="900" height="510" fill="url(#spores)"/><path fill="#eee" d="M399 121L450 140L501 121L466 150L475 177L450 157L425 177L434 150Z"/>'];
      case "resident":
        return [dark, '<path fill="#ed3930" d="M450 143L407 125L432 100ZM450 143L468 100L493 125ZM450 143L493 161L468 186ZM450 143L432 186L407 161Z"/>'];
      case "yotei":
        return ["#fffaf1", '<path stroke="#b48b3a" stroke-width="11" fill="none" d="M185 451L247 294L223 242L311 195L289 122L363 110L424 169L470 160L506 121L581 177L604 261L673 306L702 434"/><circle cx="450" cy="145" r="44" stroke="#cd9b33" stroke-width="12" fill="none"/>'];
      case "bond": return ["#b59764", badge("007", dark)];
      case "gt": return ["#fff", mirror('<path fill="#1167ce" d="M170 287L295 358L286 378L156 312Z"/><path fill="#df3650" d="M153 322L275 391L265 411L144 342Z"/>')+badge("GT",dark)];
      case "marathon": return ["#f1f3ea", mirror('<path fill="#94fa19" d="M227 95H296L195 426H169Z"/>')+badge("M",dark)];
      case "lisa": return ["#f2cee8", badge("LISA","#952b71")];
      case "edge": case "edgeblack":
        return [key === "edge" ? "#fff" : dark, `<path d="${pad}" fill="#15171c"/>`, mirror('<rect x="340" y="312" width="38" height="30" rx="8" fill="#1e2025" stroke="#787e87" stroke-width="2"/><path d="M349 320H369" stroke="#ddd" stroke-width="3"/>')];
      default: return [finish];
    }
  }
  return item => {
    const [base, motif="", controls=""] = design(item.key,item.color);
    return `<image href="/controller.svg" width="900" height="510"/>
      <g clip-path="url(#relay-shell)" class="shell-ink">
        <rect width="900" height="510" fill="${base}"/>${motif}
      </g>${controls}`;
  };
})();
