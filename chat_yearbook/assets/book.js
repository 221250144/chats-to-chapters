(() => {
  "use strict";
  const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const id = key => document.getElementById(key);
  const year = id("year"), who = id("who"), also = id("also");
  const genres = all("[data-genre]"), stories = all(".story");
  let genre = "";

  function filter() {
    const focus = year ? year.value : "all";
    const authors = [who, also].map(field => field?.value).filter(Boolean);
    let count = 0;
    for (const article of stories) {
      const { years, people, kind } = article.dataset;
      article.hidden = (focus !== "all" && !years.split(" ").includes(focus))
        || (genre !== "" && kind !== genre)
        || !authors.every(p => people.split(" ").includes(p));
      if (!article.hidden) ++count;
    }
    for (const b of genres) b.setAttribute("aria-pressed", String(b.dataset.genre === genre));
    for (const a of entries) a.hidden = id(a.hash.slice(1)).hidden;
    if (id("count")) id("count").textContent = count + " 篇";
    if (id("empty")) id("empty").hidden = count > 0;
  }

  function refresh() {
    const selected = year?.value || "all";
    if (id("range") && id("range").dataset.current !== selected) {
      id("range").dataset.current=selected;
      id("focus-day").hidden=true;
      id("range").dispatchEvent(new Event("scope-change"));
    }
    for (const panel of all("[data-view]")) panel.hidden = panel.dataset.view !== selected;
    for (const duet of all(".duets")) {
      const links = all("[data-duet]",duet);
      for (const link of links) link.hidden = selected !== "all" &&
        !id(link.dataset.duet).dataset.years.split(" ").includes(selected);
      duet.hidden = links.every(a=>a.hidden);
    }
    filter();
  }
  function selectPerson(person) {
    genre = "";
    if (who) who.value = person;
    if (also) {
      also.value = "";
      for (const option of also.options) option.disabled = Boolean(person && option.value === person);
    }
    refresh();
  }
  year?.addEventListener("change", refresh);
  for (const b of genres) b.addEventListener("click", () => {
    genre = b.dataset.genre;
    filter();
  });
  who?.addEventListener("change", () => {
    if (also.value === who.value) also.value = "";
    for (const option of also.options) option.disabled = Boolean(who.value && option.value === who.value);
    filter();
  });
  also?.addEventListener("change", filter);
  id("clear")?.addEventListener("click", () => {
    if (year) year.value = "all";
    selectPerson("");
  });
  for (const btn of all("[data-person]")) btn.addEventListener("click", () => {
    selectPerson(btn.dataset.person);
    id("stories").scrollIntoView();
    who.focus({preventScroll: true});
  });
  for (const box of all(".comparison")) {
    const choice = box.querySelector("select");
    choice.addEventListener("change", () => {
      for (const pane of all("[data-compare-year]", box)) {
        pane.hidden = pane.dataset.compareYear !== choice.value;
      }
    });
  }
  function reveal(story) {
    if (story.hidden) {
      if (year && !story.dataset.years.split(" ").includes(year.value)) year.value = "all";
      selectPerson("");
    }
    story.scrollIntoView();
    story.querySelector("h3").setAttribute("tabindex","-1");
    story.querySelector("h3").focus({preventScroll:true});
  }
  const entries = all(".contents a");
  const indexDays = new Map();
  for (const story of stories) {
    for (const date of story.dataset.dates.split(" ")) {
      if (!indexDays.has(date)) indexDays.set(date, []);
      indexDays.get(date).push(story);
    }
  }
  document.addEventListener("click", event => {
    const link = event.target.closest('a[href^="#story-"]');
    if (!link) return;
    const story = id(link.hash.slice(1));
    if (!story) return;
    event.preventDefault();
    if (id("viewer").open) id("viewer").close();
    reveal(story);
  });
  for (const btn of all("[data-plate]")) btn.addEventListener("click", () => {
    if (year) year.value = "all";
    refresh();
  });
  for (const bar of all(".mini span")) {
    const report = () => {bar.closest(".mini").nextElementSibling.textContent = bar.title};
    for (const trigger of ["click","focus","pointerover"]) bar.addEventListener(trigger, report);
  }

  function explain(target, output, pinned) {
    const cell = target.closest("rect, circle");
    const text = cell?.querySelector("title")?.textContent;
    if (!text) return;
    if (!pinned && output.dataset.pinned) return;
    if (pinned) output.dataset.pinned = "true";
    output.textContent = text;
    const date = text.match(/^(\d{4}-\d\d-\d\d) · /)?.[1];
    if (date && id("range") && pinned) {
      if (output.closest("dialog")) {
        const jumping = document.createElement("button");
        jumping.type="button";
        jumping.textContent="单看这一天　↗";
        jumping.addEventListener("click",()=>{
          viewer.close();
          id("focus-day").dataset.date=date;
          id("focus-day").click();
        });
        output.appendChild(jumping);
      } else {
        const button=id("focus-day");
        button.dataset.date=date;
        button.textContent="单看 "+date+"　↗";
        button.hidden=false;
      }
    }
    for (const story of indexDays.get(date) || []) {
      const same = output.closest("[data-view]")?.querySelector(".to-story")?.hash === "#"+story.id;
      if (same && (indexDays.get(date) || []).length>1) continue;
      const link = document.createElement("a");
      link.href = "#"+story.id;
      link.textContent = story.querySelector("h3").textContent + "　↗";
      output.appendChild(link);
    }
  }
  for (const plot of all(".plot")) {
    const label = document.createElement("output");
    label.className = "hint";
    plot.after(label);
    plot.addEventListener("pointerover", event => explain(event.target, label, false));
    plot.addEventListener("click", event => explain(event.target, label, true));
    plot.addEventListener("pointerleave", () => {delete label.dataset.pinned});
  }

  const viewer = id("viewer"), frame = id("frame");
  const files = all("template[data-png]");
  let position=0, printed=false;
  function large(enable) {
    frame.classList.toggle("enlarged",enable);
    id("zoom").textContent = enable ? "适应屏幕" : "放大";
    frame.scrollTo(0,0);
  }
  function draw(step) {
    position = (position+step+9)%9;
    id("counter").textContent = "0"+(position+1)+"　/　09";
    id("save").hidden = !printed;
    const page = id("fig-"+(position+1)).querySelector(printed ? '[data-view="all"]' : '[data-view]:not([hidden])');
    const name = page.querySelector("h3").textContent;
    id("page-name").textContent = name;
    frame.replaceChildren();
    if (printed) {
      const picture = document.createElement("img");
      picture.src = "data:image/png;base64," + files[position].content.textContent;
      picture.alt = name;
      frame.appendChild(picture);
    } else {
      const svg = page.querySelector("svg").cloneNode(true);
      const label = document.createElement("output");
      label.className = "hint";
      frame.append(svg,label);
      svg.addEventListener("click", event => explain(event.target,label,true));
    }
    large(!printed && window.innerWidth<740);
  }
  function openPage(i, album) {
    position = i;
    printed = album;
    draw(0);
    viewer.showModal();
    document.body.classList.add("reading");
  }
  id("gallery")?.addEventListener("click",()=>openPage(0,true));
  for (const b of all(".expand")) b.addEventListener("click", () => {
    openPage(Number(b.closest("figure").id.split("-")[1])-1,false);
  });
  id("zoom").addEventListener("click",()=>large(!frame.classList.contains("enlarged")));
  id("back").addEventListener("click",()=>draw(-1));
  id("next").addEventListener("click",()=>draw(1));
  id("close").addEventListener("click",()=>viewer.close());
  viewer.addEventListener("close",()=>{
    document.body.classList.remove("reading");
    frame.replaceChildren();
  });
  viewer.addEventListener("keydown",event=>{
    if (event.key==="ArrowRight") draw(1);
    if (event.key==="ArrowLeft") draw(-1);
  });
  let point;
  frame.addEventListener("touchstart",e=>{point = e.touches.length===1 ? e.touches[0] : null},{passive:true});
  frame.addEventListener("touchend",e=>{
    if (!point || frame.classList.contains("enlarged")) return;
    const t=e.changedTouches[0], dx=t.clientX-point.clientX;
    if (Math.abs(dx)>60 && Math.abs(dx)>1.5*Math.abs(t.clientY-point.clientY)) draw(dx<0 ? 1 : -1);
    point=null;
  },{passive:true});
  id("save").addEventListener("click",()=>{
    if (!printed) return;
    const a = document.createElement("a");
    a.download = files[position].dataset.png+".png";
    a.href = frame.querySelector("img").src;
    a.click();
  });
  const range = id("range");
  if (range) {
    const begin = id("from-day"), end = id("to-day");
    const totals = JSON.parse(id("by-day").content.textContent);
    const cards = [...range.querySelectorAll(".period-card")];
    const dates = Object.keys(totals).sort();
    const dayNumber = d => Date.parse(d+"T00:00:00Z")/86400000;
    const iso = n => new Date(n*86400000).toISOString().slice(0,10);
    const fmt = n => n.toLocaleString("zh-CN",{maximumFractionDigits:1});
    function compare() {
      const first=begin.min, last=end.max;
      const a=begin.value,b=end.value;
      const valid=a && b && a<=b && a>=first && b<=last;
      id("range-error").hidden=!!valid;
      id("periods").hidden=!valid;
      if (!valid) return;
      const span=dayNumber(b)-dayNumber(a)+1;
      const ranked=[{span,items:[]},{span:dayNumber(last)-dayNumber(first)+1-span,items:[]}];
      for(const day of dates) {
        if(day<first || day>last) continue;
        ranked[day>=a && day<=b ? 0 : 1].items.push(day);
      }
      const values=ranked.map(({items,span})=>{
        const count=items.reduce((n,d)=>n+totals[d],0);
        return {count,days:items.length,mean:span?count/span:0,span};
      });
      const max=Math.max(1,...values.map(v=>v.mean));
      cards.forEach((card,i)=>{
        const v=values[i];
        card.querySelector("b").textContent=v.span ? fmt(v.mean)+" 条 / 天" : "—";
        card.querySelector("p").textContent=v.span ? fmt(v.count)+" 条文字 · "+v.span+" 天里有 "+v.days+" 天发言" : "已选中整个时段";
        card.querySelector("i").style.width = (v.mean/max)*100+"%";
      });
      const links=range.querySelector(".range-stories");
      links.replaceChildren();
      for(const story of stories) {
        if (!story.dataset.dates.split(" ").some(d=>d>=a && d<=b)) continue;
        const anchor=document.createElement("a");
        anchor.href="#"+story.id;
        anchor.textContent=story.querySelector("h3").textContent + "　↗";
        links.append(anchor);
      }
    }
    function resetDates() {
      const y=year?.value || "all";
      const current=dates.filter(d=>y==="all" || d.startsWith(y+"-"));
      const first=current[0], last=current[current.length-1];
      begin.min=end.min=first;
      begin.max=end.max=last;
      const brightest=current.reduce((best,d)=>totals[d]>totals[best]?d:best,first);
      let start=Math.max(dayNumber(first),dayNumber(brightest)-3);
      const finish=Math.min(dayNumber(last), start+6);
      start=Math.max(dayNumber(first),finish-6);
      if (dayNumber(last)-dayNumber(first)<7) begin.value=end.value=brightest;
      else {begin.value=iso(start);end.value=iso(finish);}
      compare();
    }
    for (const field of [begin,end]) field.addEventListener("change",compare);
    id("peak-range").addEventListener("click",resetDates);
    id("focus-day").addEventListener("click",()=>{
      begin.value=end.value=id("focus-day").dataset.date;
      compare();
      range.scrollIntoView();
    });
    range.addEventListener("scope-change",resetDates);
    resetDates();
  }
  refresh();
})();
