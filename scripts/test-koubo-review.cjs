/* Driven by test-koubo-review.py --browser. Never attach to a running browser. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const path=require("node:path");
const fs=require("node:fs/promises");

(async()=>{
  const board=process.argv[2];
  const browser=await chromium.launch({headless:true,args:["--mute-audio"],executablePath:process.env.REVIEW_BROWSER||undefined});
  const failures=[];
  try{
    const context=await browser.newContext({viewport:{width:1340,height:840},acceptDownloads:true,offline:true});
    context.setDefaultTimeout(6500);
    context.on("page",page=>page.on("pageerror",e=>failures.push(e.message)));
    let p=await context.newPage();
    const key=s=>p.keyboard.press(s);
    const text=selector=>p.locator(selector).innerText();
    const loaded=async i=>p.waitForFunction(n=>{
      const m=document.querySelector("video");
      return Number(document.getElementById("clips").value)===n && m.readyState>1 && !m.seeking &&
        !document.getElementById("play").disabled;
    },i);
    const atFrame=async f=>p.waitForFunction(n=>{
      const movie=document.querySelector("#movie");
      const clip=JSON.parse(document.querySelector("#review-data").textContent).clips[Number(document.querySelector("#clips").value)-1];
      return !movie.seeking&&movie.readyState>=2&&Number(document.querySelector("#track").getAttribute("aria-valuenow"))===n&&
        movie.currentTime*1e6>=clip.pts[n]&&movie.currentTime*1e6<clip.pts[n+1];
    },f);
    const seek=async (f,input="#"+f)=>{
      await p.click("#seekTo");
      await p.fill("#destination",input);
      await key("Enter");
      await atFrame(f);
    };
    const stroke=async (tool,a,b,area="#surface")=>{
      if(tool)await p.click('[data-tool="'+tool+'"]');
      const rect=await p.locator(area).boundingBox();
      const move=([x,y],steps)=>p.mouse.move(rect.x+x*rect.width,rect.y+y*rect.height,{steps});
      await move(a,1);await p.mouse.down();await move(b,14);await p.mouse.up();
    };
    const presented=async targets=>p.evaluate(async list=>{
      const v=document.querySelector("video"),q=id=>document.getElementById(id);
      const clips=JSON.parse(q("review-data").textContent).clips;
      const ts=clips[Number(q("clips").value)-1].pts;
      const observed=[];
      for(const f of list){
        const us=await new Promise((resolve,reject)=>{
          const timeout=setTimeout(()=>reject(Error("未显示第 "+f+" 帧")),2000);
          v.requestVideoFrameCallback((now,m)=>{clearTimeout(timeout);resolve(Math.round(m.mediaTime*1e6));});
          q("seekTo").click();q("destination").value="#"+f;q("jump").querySelector("form").requestSubmit();
        });
        if(Math.abs(us-ts[f])>1)observed.push({f,us,expected:ts[f]});
      }
      return observed;
    },targets);
    const canonical=pathToFileURL(board).href;
    if(process.argv[3]==="--style"){
      const file=process.argv[4],candidate=n=>p.locator("#styleTabs button").nth(n-1);
      await p.goto(canonical);await loaded(1);
      assert.equal(await p.locator("#styleTabs button").count(),2);
      assert.equal(await p.locator("#category").inputValue(),"空镜");
      await seek(63);await candidate(2).click();await loaded(2);await atFrame(63);
      assert.equal(await text("#styleState"),"同帧对比");
      await p.click("#chooseStyle");
      assert.equal(await text("#styleState"),"已选 B 款");
      await candidate(1).click();await loaded(1);await atFrame(63);
      await p.reload();await loaded(1);await atFrame(63);
      assert.equal(await text("#styleState"),"已选 B 款");
      const save=p.waitForEvent("download");await p.click("#export");
      await (await save).saveAs(file);await p.click("#saved");
      const reply=JSON.parse(await fs.readFile(file,"utf8"));
      assert.equal(reply.styleChoice,2);assert.equal(reply.notes.length,0);
      await p.click("#chooseStyle");assert.equal(await text("#styleState"),"已选 A 款");
      await p.click("#chooseStyle");assert.equal(await text("#styleState"),"同帧对比");
      await p.setInputFiles("#file",file);
      await p.waitForFunction(()=>document.querySelector("#styleState").innerText==="已选 B 款");
      await p.setViewportSize({width:375,height:750});
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await p.click("#chooseStyle");
      await p.setViewportSize({width:1340,height:840});
      await p.goto("about:blank");await fs.copyFile(process.argv[5],board);
      await p.goto(canonical);await loaded(1);
      assert.ok(await p.locator("#styleBar").isHidden());
      assert.match(await text("#historyNotice"),/选款 A/);
      await p.click("#historyNotice [aria-label='查看旧批注']");
      assert.match(await text("#historyList"),/解释画面选款 A/);
      const old=p.waitForEvent("download");await p.click("#exportHistory");
      await (await old).saveAs(file+".previous");await p.click("#saved");
      assert.deepEqual(failures,[]);return;
    }
    if(process.argv[3]==="--parts"){
      await p.goto(canonical);await loaded(1);await p.click("#marksTab");
      assert.equal(await p.locator("#locations button").count(),2);
      await p.fill("#query","放大依据");
      assert.equal(await p.locator("#list .cue").count(),1);
      await p.click(".actions .showAt");await atFrame(3);
      await p.click(".actions .doneAt");await atFrame(5);
      await p.click(".actions summary button");await atFrame(10);
      await p.fill("#query","提示音");
      await p.click(".cue .body");await atFrame(4);
      await p.locator(".soundLinks button").first().click();await atFrame(5);
      await p.fill("#query","转折");
      await p.click(".soundLinks button");await atFrame(118);
      await p.fill("#query","");
      await p.locator("#locations button").filter({hasText:"空镜"}).click();
      await p.waitForFunction(()=>!document.querySelector("video").paused);
      await p.waitForFunction(()=>document.querySelector("#locations .active")===null,{}, {timeout:7000});
      await atFrame(119);
      assert.equal(await p.locator("#movie").evaluate(v=>v.paused),true);
      await p.locator("#locations button").filter({hasText:"花字"}).click();
      await p.waitForFunction(()=>!document.querySelector("video").paused);
      await p.locator(".cue .body").filter({hasText:"第一镜"}).click();await atFrame(2);
      assert.equal(await p.locator("#locations .active").count(),0);
      await p.fill("#query","强调动作");await p.click(".doneAt");await atFrame(62);
      await p.click("#nextClip");await loaded(2);await p.click("#marksTab");
      assert.equal(await p.locator("#locations button").count(),0);
      assert.deepEqual(failures,[]);
      return;
    }
    if(process.argv[3]==="--timeline"){
      await p.goto(canonical);await loaded(1);
      const track=await p.locator("#track").boundingBox();
      const point=f=>[track.x+track.width*(f+.5)/120,track.y+track.height*.78];
      const clock=async code=>assert.equal(await text("#seekTo"),code);
      const add=async (frame,msg)=>{await seek(frame);await p.fill("#message",msg);await p.click("#add");};
      const ids=async expected=>{
        assert.deepEqual(await p.locator("#list .num").allTextContents(),expected);
        assert.deepEqual(await p.locator("#pins button").allTextContents(),expected.map(n=>String(Number(n.slice(1)))));
      };
      assert.equal(await text("#duration"),"00:00:04:00");
      assert.ok((await p.locator("#ticks span").allTextContents()).includes("00:00:01:00"));
      await seek(12,"00:00:00:12");
      const base=await p.locator("#head").boundingBox();
      const original=await p.locator("#surface").screenshot();
      await p.mouse.move(...point(90));
      await p.waitForFunction(()=>{
        const m=document.querySelector("#preview");
        return m.muted&&m.paused&&!m.seeking&&Math.floor(m.currentTime*30)===90&&getComputedStyle(m).opacity==="1";
      });
      assert.ok(await p.isVisible("#skimmer"));
      assert.ok(Math.abs((await p.locator("#skimmer").boundingBox()).x+1-point(90)[0])<1);
      assert.deepEqual(await p.locator("#head").boundingBox(),base);
      await atFrame(12);await clock("00:00:03:00");
      assert.equal(await text("#anchor"),"00:00:00:12");
      const preview=await p.locator("#surface").screenshot();
      assert.ok(!preview.equals(original));
      await p.mouse.move(6,6);
      assert.equal(await p.isVisible("#skimmer"),false);
      await clock("00:00:00:12");
      assert.ok(original.equals(await p.locator("#surface").screenshot()));
      await p.mouse.click(...point(90));await atFrame(90);
      assert.ok(preview.equals(await p.locator("#surface").screenshot()),"预览必须与定位后的实际画面一致");
      await p.mouse.move(...point(19));await p.mouse.down();await atFrame(19);
      await p.mouse.move(...point(106),{steps:7});await atFrame(106);
      await p.mouse.move(...point(40),{steps:9});await p.mouse.up();await atFrame(40);
      assert.equal(await p.isVisible("#bounds"),false);
      assert.equal(await p.isVisible("#region"),false);
      await p.click("#range");await p.mouse.click(...point(48));await p.click("#out");
      assert.equal(await text("#in"),"起 00:00:01:10");
      assert.equal(await text("#out"),"止 00:00:01:18");
      await stroke(null,[.42,.72],[.81,.72],"#track");
      assert.equal(await text("#out"),"止 00:00:01:18");
      await p.click("#point");
      // Chronological labels must not depend on the order the user found issues.
      await add(92,"片尾");await add(14,"开头");await add(40,"中间");
      await ids(["N001","N002","N003"]);
      await p.locator('[title="编辑批注"]').nth(2).click();
      await p.locator('[title="删除批注"]').nth(1).click();
      assert.match(await text("#question"),/N002/);
      await p.click("#accept");await ids(["N001","N002"]);
      assert.equal(await text("#captionTitle"),"编辑 N002");
      assert.equal(await p.inputValue("#message"),"片尾");
      await p.fill("#message","片尾改动");await p.click("#add");await atFrame(92);
      await p.reload();await loaded(1);await ids(["N001","N002"]);
      await p.click("#search");await p.fill("#query","N002");
      assert.equal(await text("#list .body"),"片尾改动");await p.click("#closeSearch");
      await add(98,"再加一个");await ids(["N001","N002","N003"]);
      await p.locator('[title="删除批注"]').last().click();await p.click("#accept");
      await add(105,"最后一句");await ids(["N001","N002","N003"]);
      await p.locator(".status").first().click();await p.click("[data-filter=open]");
      assert.deepEqual(await p.locator("#list .num").allTextContents(),["N002","N003"]);
      await p.click("#nextClip");await loaded(2);
      await seek(59,"00：00：00：59");await clock("00:00:00:59");
      await key("ArrowRight");await atFrame(60);await clock("00:00:01:00");
      await p.click("#seekTo");await p.fill("#destination","00:00:01:60");await key("Enter");
      assert.match(await text("#invalid"),/00:00:03:59/);await key("Escape");
      await seek(72,"00:00:01:12");await clock("00:00:01:12");
      await p.fill("#message","另一条");await p.click("#add");await ids(["N004"]);
      const waiting=p.waitForEvent("download");await p.click("#export");
      const dl=await waiting,download=path.join(path.dirname(board),dl.suggestedFilename());
      await dl.saveAs(download);await p.click("#saved");
      await p.setInputFiles("#file",download);await p.click("#accept");await ids(["N004"]);
      await p.click("#prevClip");await loaded(1);await ids(["N001","N002","N003"]);
      assert.deepEqual(await p.locator("#list .body").allTextContents(),["开头","片尾改动","最后一句"]);
      await p.locator("#pins button").nth(1).click();await atFrame(92);
      assert.deepEqual(failures,[]);
      return;
    }
    if(process.argv[3]==="--history"){
      const [, , , ,v2,v3,proposal]=process.argv;
      const download=async selector=>{
        const pending=p.waitForEvent("download");
        await p.click(selector);
        const file=await pending;
        await file.saveAs(path.join(path.dirname(board),file.suggestedFilename()));
        await p.click("#saved");
        assert.equal(await p.isVisible("#handoff"),false);
      };
      await p.goto(canonical);await loaded(1);
      await p.click("#marksTab");
      for(const [line,frame] of [["拼接",60],["未对稿 · 仅复听",Number(proposal)]]){
        await p.locator(".cue").filter({hasText:line}).locator(".body").click();
        await atFrame(frame);
      }
      await p.click("#notesTab");
      await stroke("ellipse",[.15,.27],[.51,.6]);
      await p.fill("#message","保留圈里这几个字");await p.click("#add");
      await p.click("#nextClip");await loaded(2);await seek(72);
      await stroke("rect",[.42,.24],[.82,.74]);
      await p.fill("#message","第二条要停一下");await p.click("#add");
      await p.close();
      p=await context.newPage();await p.goto(canonical);await loaded(2);
      assert.equal(await text("#total"),"2");
      await fs.copyFile(v2,board);await p.reload();await loaded(1);
      assert.equal(await text("#count"),"0");
      assert.match(await text("#historyNotice"),/旧版 V1 有 2 条批注待导出/);
      await p.click('[title="查看旧批注"]');
      assert.equal(await p.locator(".oldNote").count(),2);
      const diagrams=p.locator(".oldNote svg");
      assert.equal(await diagrams.count(),2);
      for(const width of [1340,390]){
        await p.setViewportSize({width,height:840});
        const boxes=await diagrams.evaluateAll(items=>items.map(s=>[s.clientWidth,s.clientHeight]));
        assert.ok(Math.abs(boxes[0][0]/boxes[0][1]-9/16)<.03);
        assert.ok(Math.abs(boxes[1][0]/boxes[1][1]-16/9)<.03);
      }
      await p.setViewportSize({width:1340,height:840});
      assert.match(await text("#historyList"),/00:00:01:12/);
      await download("#exportHistory");
      await p.reload();await loaded(1);
      assert.match(await text("#historyNotice"),/已导出/);
      await seek(17);await p.fill("#message","先别切走");
      await fs.copyFile(v3,board);await p.reload();await loaded(1);
      assert.equal(await p.locator(".recovery").count(),2);
      assert.match(await text("#historyNotice"),/1 份草稿/);
      assert.equal(await p.inputValue("#message"),"");
      await download('.recovery:first-child [title="导出旧版批注"]');
      for(const old of [2,1]){
        const line=p.locator(".recovery").filter({hasText:"旧版 V"+old});
        await line.locator('[title="不再提醒此版"]').click();await p.click("#accept");
      }
      await p.reload();await loaded(1);
      assert.equal(await p.isVisible("#historyNotice"),false);
      assert.deepEqual(failures,[]);
      return;
    }
    await p.setViewportSize({width:660,height:806});
    const entry=pathToFileURL(process.argv[3]).href;
    await p.goto(entry);
    assert.equal(p.url(),entry);
    assert.match(await text("body"),/审核工作台\.html/);
    assert.equal(await p.locator("video").count(),0);
    {
      await p.goto(canonical,{waitUntil:"commit"});
      await p.waitForURL(canonical);
      await loaded(1);
      assert.equal(await text("h1"),"审核工作台");
      assert.equal(await p.evaluate(()=>document.characterSet),"UTF-8");
      assert.equal((await text("body")).includes("\uFFFD"),false);
      const logo=await p.locator(".brand svg").boundingBox();
      assert.ok(logo.height>0 && logo.height<50,"入口缺少工作台样式");
      assert.ok(await p.isVisible("#movie"));
      await p.waitForFunction(()=>document.querySelector("#film img")?.naturalWidth>0);
      assert.equal(await p.isVisible("#error"),false);
    }
    await p.setViewportSize({width:1340,height:840});
    await p.click("#play");
    await p.waitForFunction(()=>document.querySelector("video").currentTime>.15);
    await key("Space");
    await p.waitForFunction(()=>document.querySelector("video").paused);
    await seek(30);
    await stroke("ellipse",[.2,.25],[.7,.6]);
    await stroke("rect",[.5,.55],[.35,.45]);
    await stroke("arrow",[.9,.75],[.23,.31]);
    await stroke("pen",[.3,.4],[.8,.9]);
    await p.click("#undo");assert.equal(await text("#drawCount"),"3 处标记");
    await stroke("pen",[.35,.5],[.8,.9]);
    await p.click("#hideMarks");assert.equal(await p.isVisible("#art"),false);
    await p.click("#hideMarks");
    await key("ArrowLeft");await key("ArrowLeft");await key("i");await key("Shift+ArrowRight");await key("o");
    await p.fill("#message","第一条，圈里换行");
    await key("Control+Enter");assert.equal(await text("#count"),"1");
    await p.click(".entry .body");
    assert.equal(await text("#seekTo"),"00:00:01:00");
    await p.click('.entry [title="编辑批注"]');
    await p.fill("#message","只改这一条，保留标点 <span>原文</span>");
    await p.click("#add");assert.match(await text(".entry .body"),/<span>原文/);
    assert.equal(await p.locator(".entry .body span").count(),0);
    await p.click("#loop");
    await p.waitForFunction(()=>document.querySelector("video").currentTime>1.08);
    await p.waitForFunction(()=>document.querySelector("video").currentTime<1.04);
    await p.click("#play");await p.click("#nextClip");await loaded(2);
    assert.deepEqual(await presented([1,2,60,119,120,207,239]),[]);
    await p.click("#marksTab");
    await p.locator(".cue").nth(1).click();
    assert.equal(await text(".cue.focus .body"),"第二句");
    await p.locator(".cue").nth(1).locator("button.icon").click();
    await p.fill("#message","这句停一帧");
    await p.reload();await loaded(2);
    assert.equal(await p.inputValue("#message"),"这句停一帧");
    await p.click("#add");
    await p.click("#nextClip");await loaded(3);
    assert.deepEqual(await presented([2,8,14,37,49,58]),[]);
    await stroke(null,[.1,.65],[.8,.65],"#track");
    assert.equal(await p.isVisible("#bounds"),false);
    assert.equal(await p.isVisible("#region"),false);
    const actualTime=await text("#seekTo");
    await seek(14);await seek(14,await text("#seekTo"));
    assert.match(actualTime,/^00:00:03:\d\d$/);
    await seek(11);
    await p.fill("#message","已核实");await p.click("#add");
    await p.click(".status");await p.click("[data-filter=open]");
    assert.equal(await p.locator(".entry").count(),0);
    await p.click("[data-filter=resolved]");assert.equal(await p.locator(".entry").count(),1);
    await p.setViewportSize({width:390,height:844});
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    const waiting=p.waitForEvent("download");await p.click("#export");
    const dl=await waiting;
    const result=path.join(path.dirname(board),dl.suggestedFilename());
    await dl.saveAs(result);await p.click("#handoff button.primary");
    const bundle=JSON.parse(await fs.readFile(result,"utf8"));
    assert.equal(bundle.notes.length,3);
    assert.equal(bundle.notes[0].status,"open");
    assert.equal(bundle.notes[0].text.includes("保留标点"),true);
    assert.equal(JSON.stringify(bundle).includes(path.dirname(board)),false);
    await p.setViewportSize({width:1280,height:780});
    await p.click('.entry [title="删除批注"]');await p.click("#accept");
    assert.equal(await text("#total"),"2");
    const invalid={...bundle,review:"old"};
    await p.setInputFiles("#file",{name:"旧版.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(invalid))});
    await p.waitForFunction(()=>document.querySelector("#toast").textContent.includes("版本不同"));
    assert.equal(await text("#total"),"2");
    await p.setInputFiles("#file",result);await p.click("#accept");
    assert.equal(await text("#total"),"3");
    await p.selectOption("#clips","1");await loaded(1);
    await p.click(".entry .body");assert.equal(await text("#seekTo"),"00:00:01:00");
    assert.equal(await p.locator("#art > *").count(),8);
    await p.click("#zoomIn");assert.equal(await text("#resetZoom"),"150%");
    await p.click("#resetZoom");await p.click("#expand");await key("Escape");
    assert.equal(await p.isVisible("#sidebar"),true);
    assert.deepEqual(failures,[]);
  }finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
