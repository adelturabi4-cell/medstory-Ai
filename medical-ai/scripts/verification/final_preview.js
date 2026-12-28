function showEvaluation(){
 const archive=JSON.parse(el('final-evaluation').textContent);
 const root=document.querySelector('main');
 const reports=archive.reports;
 const select=node('select',''),lang=node('select',''),nav=node('div',''),panel=node('section','');
 const tabs=['Report','Extraction','Story comparison','Scenes','Errors','JSON'];
 const buttons=tabs.map(name=>node('button',name));
 let current=0;
 nav.className='row';
 select.setAttribute('aria-label','Fictional report');
 lang.setAttribute('aria-label','Narration language');
 reports.forEach((r,i)=>select.add(new Option(r.id+' · '+r.expected.lang.toUpperCase()+' · '+r.expected.mode+' · '+r.expected.source.split('\n')[1],i)));
 lang.add(new Option('English','en'));lang.add(new Option('العربية','ar'));
 const back=node('a','Back to review');back.href='/';
 root.replaceChildren(node('h1','Unseen reports'),node('p','Fictional data · Simulated review · Read-only · No clinical validation'),
  select,lang,back,nav,panel);
 select.style.maxWidth='100%';nav.style.margin='18px 0';
 nav.append(...buttons);
 function block(label,value){
  const item=node('article',''),text=node('pre',typeof value==='string'?value:JSON.stringify(value,null,2));
  text.dir='auto';item.append(node('b',label),text);panel.append(item)
 }
 function render(){
  const r=reports[Number(select.value)],language=lang.value;
  panel.replaceChildren();
  buttons.forEach((button,i)=>{button.className=i===current?'primary':'';button.setAttribute('aria-pressed',i===current)});
  if(current===0){
   const img=node('img','');img.src='data:image/png;base64,'+archive.images[r.id];
   img.alt=r.id+' fictional report';img.style.maxWidth='100%';panel.append(img);
   block('Original transcription',r.expected.source);
   if(r.page)block('Ingested text · '+r.page.method,r.page.text);
  }else if(current===1){
   block('Expected facts',[...r.expected.entities,...r.expected.labs,...r.expected.extra]);
   block('Extracted candidates',r.candidates);
   block('Accepted by simulated review',r.verified?.facts);
   block('Understanding',r.understanding?.summary);
  }else if(current===2||current===3){
   const grid=node('div','');grid.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:24px';
   panel.append(grid);
   for(const [mode,label] of [['template','Deterministic storytelling'],['qwen','Qwen Constrained']]){
    const column=node('div',''),plan=r.plans?.[mode],stats=r.checks?.[mode];
    column.append(node('h2',label));grid.append(column);
    if(!plan){column.append(node('p',r.failures[mode]||'Unavailable'));continue}
    column.append(node('small',stats.scenes+' scenes · '+stats.seconds+' s estimated'));
    for(const scene of plan.scenes){
     const card=node('article',''),text=node('p',scene['narration_'+language]);
     text.dir=language==='ar'?'rtl':'ltr';
     if(current===3){
      const title=node('b',scene.scene_id+' · '+scene.title[language]);title.dir='auto';
      const display=node('p',scene.on_screen_text[language]);display.dir='auto';
      card.append(title,display);
     }
     card.append(text);
     if(current===3){
      const details=[scene.duration_seconds+' s',scene.camera_instructions,scene.animation_instructions,...scene.anatomical_targets];
      card.append(node('small',details.join(' · ')),node('small',[...scene.patient_fact_ids,...scene.medical_evidence_ids].join(' · ')));
      for(const source of scene.source_references)card.append(node('small',source.source_id+' · p. '+source.page+' · '+source.start+'–'+source.end));
     }
     column.append(card)
    }
   }
  }else if(current===4){
   block('Pipeline failures',r.failures);
   if(r.extraction){
    block('Text differences',r.text_errors);
    block('Missing entities',r.extraction.missing);
    block('Unexpected entities',r.extraction.unexpected);
    block('Assertion errors',r.extraction.assertion_errors);
    block('Lab mismatches',r.extraction.labs.filter(x=>!x.checks.exact).concat(r.extraction.extra_labs));
    block('Missing follow-up or date',r.missing_extra);
    block('Withheld from review',r.skipped);
    block('Scene checks',r.checks);
    block('Narrative notes',r.editorial);
   }
  }else block('Complete report JSON',r);
 }
 buttons.forEach((button,i)=>button.onclick=()=>{current=i;render()});
 select.onchange=lang.onchange=render;
 render()
}
if(new URLSearchParams(location.search).has('evaluation'))showEvaluation();
