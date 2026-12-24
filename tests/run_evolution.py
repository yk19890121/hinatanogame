"""Isolated Chromium. Pass a URL to check a deployment or use a local HTTP server."""
from shutil import which
from sys import argv
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which('chromium'))
    page = browser.new_page(viewport={'width': 844, 'height': 390})
    page.set_default_timeout(60000)
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('response', lambda r: errors.append(r.url)
            if '/assets/evolution/' in r.url and r.status >= 400 else None)
    page.goto(argv[1] if len(argv)>1 else 'http://127.0.0.1:8766/', wait_until='domcontentloaded')
    page.fill('.nickname', 'テスト')
    page.click('#makePlayer')
    page.click('#freePlay')
    result = page.evaluate("""async()=>{
      const G=Game;
      const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
      for(const key of ['voice','music','sfx']) G.setSetting(key,false);
      const ids=new Set(), sheetIds=new Set(), frames=new Set();
      let shows=0;
      const counts=STAGES.map((_,i)=>buildLevel(i).dumbbells.length);
      assert(counts.every(n=>n>=50),'dumbbells');
      const originalStart=Evolution.start;
      const ctx=document.createElement('canvas').getContext('2d');
      ctx.canvas.width=ctx.canvas.height=320;
      for(let k=0;k<7;k++){
        // Exercise each random bucket without changing the RNG for enemies or music.
        Evolution.start=()=>{
          const rng=Math.random;
          try{Math.random=()=>(k+.5)/7; return originalStart()}
          finally{Math.random=rng}
        };
        G.setPlayMode(k===1?'adult':'normal');
        G.setLevel(k===2?8:1);
        G.startStage(k%4);
        const h=G.hero, evo=h.evolution;
        assert(!G.stats.db && !evo.rank && dbGoal.textContent==='/ 20','reset');
        ids.add(evo.id);
        await Promise.all(evo.sheets.map(s=>s.img.decode()));
        const hitbox=[h.w,h.h];
        for(let n=1;n<=71;n++){
          G.level.dumbbells.push({x:h.x,y:h.y-60,taken:false,phase:0});
          G.updatePlay(1/60,h.y);
          const rank=n<20?0:n<50?1:2;
          assert(G.stats.db===n && +dbCount.textContent===n && evo.rank===rank,'count '+n);
          assert(dbGoal.textContent===(n<20?'/ 20':n<50?'/ 50':'★'),'goal');
          if(n===20 || n===50){
            const s=evo.sheets[rank-1];
            assert(s.img.src.endsWith(evo.id+'-'+rank+'.webp'),'family');
            sheetIds.add(s.img.src);
            // へんしんシーン: せかいは とまり、おわると もとに もどる
            assert(G.show && document.body.classList.contains('evolving'),'show');
            const before=[G.time,h.x];
            let steps=0;
            while(G.show && steps<720){ G.update(1/120); if(steps++%12===0) G.render(); assert(!G.show || (G.time===before[0] && h.x===before[1]),'frozen'); }
            assert(!G.show && !document.body.classList.contains('evolving'),'show ends');
            shows++;
            const visited=new Set();
            const draw=ctx.drawImage.bind(ctx);
            ctx.drawImage=(img,x,y,w,height,...rest)=>{
              assert(img===s.img && x>=0 && y>=0 && x+w<=img.width && y+height<=img.height,'bounds');
              visited.add(x+','+y);
              frames.add(img.src+':'+x+','+y);
              draw(img,x,y,w,height,...rest);
            };
            ctx.save();
            ctx.translate(160-h.x,220-h.y);
            for(let frame=0;frame<30;frame++){
              ctx.clearRect(h.x-160,h.y-220,320,320);
              h.facing=frame%2?1:-1;
              assert(Evolution.draw(ctx,h,frame,false),'image');
              const alpha=ctx.getImageData(0,0,320,320).data;
              let filled=0;
              for(let i=3;i<alpha.length;i+=4)if(alpha[i]>160)filled++;
              assert(filled>2500 && filled<38000,'empty or opaque '+s.img.src+' '+frame);
            }
            ctx.restore();
            delete ctx.drawImage;
            assert(visited.size===16,'poses');
            G.pause();G.resume();
            G.respawn(true);
            assert(G.hero.evolution===evo && h.w===hitbox[0] && h.h===hitbox[1],'respawn');
          }
        }
        assert(G.dbCheer===1 && evo.rank===2,'35 cycle');
        G.startDemo();
        assert(!G.hero.evolution,'demo');
      }
      Evolution.start=originalStart;
      assert(shows===14,'shows '+shows);
      return [[...ids].sort(),sheetIds.size,frames.size,counts];
    }""")
    assert result[:3] == [['04','05','09','10','11','14','16'],14,224], result
    assert not errors, errors
    print('OK: families, sheets, poses, dumbbells per stage',result)
    browser.close()
