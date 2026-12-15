const API_BASE = "https://gitscope-kwvh.onrender.com";
const $=id=>document.getElementById(id);let current=null;
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=n=>{if(!n)return"0 B";const u=["B","KB","MB","GB"];let i=0;while(n>=1024&&i<3){n/=1024;i++}return n.toFixed(i?1:0)+" "+u[i]};
function status(s){$("status").textContent=s}
document.querySelectorAll(".tab").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("active",x===b));$("github-form").classList.toggle("hidden",b.dataset.tab!=="github");$("local-form").classList.toggle("hidden",b.dataset.tab!=="local");status("")}));
document.querySelectorAll(".view-tab").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll(".view-tab").forEach(x=>x.classList.toggle("active",x===b));document.querySelectorAll(".view-section").forEach(x=>x.classList.add("hidden"));$("view-"+b.dataset.view).classList.remove("hidden")}));
$("github-form").addEventListener("submit",e=>{e.preventDefault();analyze($("repo-url").value.trim(),null)});
$("local-form").addEventListener("submit",e=>{e.preventDefault();const f=$("zip-file").files[0];if(f)analyze(null,f)});
async function analyze(url,file){
  $("workspace").classList.remove("hidden");
  $("file-tree").innerHTML='<div class="empty">Waiting for GitHub tree…</div>';
  $("repo-name").textContent="Connecting…";
  $("repo-description").textContent="";
  $("file-count").textContent="0"; $("folder-count").textContent="0"; $("repo-size").textContent="0 B";
  status("Starting a real repository scan…");
  try {
    if(file){
      const fd=new FormData(); fd.append("archive",file);
      const r=await fetch(API_BASE+"/api/analyze/zip",{method:"POST",body:fd});
      const d=await r.json(); if(!r.ok) throw Error(d.error||"Analysis failed");
      current={...d,url}; render(d); status("ZIP scan complete."); $("workspace").scrollIntoView({behavior:"smooth",block:"start"}); return;
    }
    const response=await fetch(API_BASE+"/api/analyze/github/stream",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})});
    if(!response.ok) {const err=await response.json(); throw Error(err.error||"Scan failed");}
    if(!response.body) throw Error("Your browser does not support live scan streaming.");
    const reader=response.body.getReader(), decoder=new TextDecoder(); let buffer="", failed=false;
    while(true){
      const {value,done}=await reader.read(); if(done) break;
      buffer+=decoder.decode(value,{stream:true});
      let split;
      while((split=buffer.indexOf("\n\n"))!==-1){
        const block=buffer.slice(0,split); buffer=buffer.slice(split+2);
        const type=(block.match(/^event:\s*(.+)$/m)||[])[1]; const dataLine=(block.match(/^data:\s*(.+)$/m)||[])[1];
        if(!type||!dataLine) continue;
        const data=JSON.parse(dataLine);
        if(type==="stage") status(data.message+(data.processed!=null?" · "+data.processed+"/"+data.total+" files indexed":""));
        if(type==="meta"){ $("repo-name").textContent=data.repo; $("repo-description").textContent=data.description; $("branch-name").textContent=data.branch; $("repo-stars").textContent=(data.stars||0).toLocaleString()+" stars"; const link=$("repo-link");link.href=data.github_url;link.classList.remove("hidden"); }
        if(type==="progress"){
          renderTree(data.files); $("file-count").textContent=data.processed.toLocaleString();
          $("folder-count").textContent=(new Set(data.files.flatMap(f=>{const p=f.path.split("/");return p.slice(0,-1).map((_,i)=>p.slice(0,i+1).join("/"))}))).size.toLocaleString();
          $("repo-size").textContent=fmt(data.files.reduce((n,f)=>n+f.size,0));
          status("Building the real file tree · "+data.processed.toLocaleString()+" / "+data.total.toLocaleString()+" files");
        }
        if(type==="failure"){failed=true;throw Error(data.error||"Scan failed");}
        if(type==="complete"){current={...data,url};render(data);status("Scan complete · "+data.file_count.toLocaleString()+" files indexed");}
      }
    }
    if(!current||current.url!==url) {if(!failed) throw Error("Scan ended before a complete result arrived.");}
    $("workspace").scrollIntoView({behavior:"smooth",block:"start"});
  } catch(e){status(e.message); if(!$("file-tree").textContent.trim()) $("file-tree").innerHTML='<div class="empty">No tree was returned.</div>';}
}
function render(d){$("repo-name").textContent=d.repo;$("repo-description").textContent=d.description||"";$("file-count").textContent=d.file_count.toLocaleString();$("folder-count").textContent=d.folder_count.toLocaleString();$("repo-size").textContent=fmt(d.total_bytes);$("branch-name").textContent=d.branch||"—";$("repo-stars").textContent=d.stars!=null?d.stars.toLocaleString()+" stars":d.source==="local"?"Local archive":"";const l=$("repo-link");if(d.github_url){l.href=d.github_url;l.classList.remove("hidden")}else l.classList.add("hidden");renderTree(d.files);const max=Math.max(1,...d.languages.map(x=>x.files));$("languages").innerHTML=d.languages.length?d.languages.map(x=>'<div class="lang-row"><span>'+esc(x.name)+'</span><div class="bar"><i style="width:'+(x.files/max*100)+'%"></i></div><b>'+x.files+'</b></div>').join(""):'<div class="empty">No recognized languages.</div>';$("largest").innerHTML=d.largest.map(x=>'<div class="largest-row"><span>'+esc(x.path)+'</span><small>'+fmt(x.size)+'</small></div>').join("")||'<div class="empty">No files found.</div>';renderDependencies(d.dependencies||[]);renderActivity(d);$("dep-count").textContent=(d.dependencies||[]).reduce((n,x)=>n+x.count,0)}
function renderTree(files){const root={};files.forEach(f=>{let n=root;const parts=f.path.split("/");parts.forEach((p,i)=>{n[p]??={children:{},file:null};if(i===parts.length-1)n[p].file=f;n=n[p].children})});function make(obj){return Object.entries(obj).sort((a,b)=>{const ad=Object.keys(a[1].children).length>0,bd=Object.keys(b[1].children).length>0;return ad===bd?a[0].localeCompare(b[0]):ad?-1:1}).map(([name,item])=>{const folder=Object.keys(item.children).length>0;return '<div class="tree-node"><div class="tree-row" '+(folder?'data-folder="1"':'data-path="'+esc(item.file.path)+'"')+'><span class="tree-icon">'+(folder?"▸":"◇")+'</span><span class="tree-name">'+esc(name)+'</span>'+(item.file?'<span class="tree-size">'+fmt(item.file.size)+'</span>':'')+'</div>'+(folder?'<div class="tree-children hidden">'+make(item.children)+'</div>':'')+'</div>'}).join("")} $("file-tree").innerHTML=files.length?make(root):'<div class="empty">No files to display.</div>'; $("file-tree").querySelectorAll("[data-folder]").forEach(row=>row.addEventListener("click",()=>{const child=row.nextElementSibling;child.classList.toggle("hidden");row.querySelector(".tree-icon").textContent=child.classList.contains("hidden")?"▸":"▾"})); $("file-tree").querySelectorAll("[data-path]").forEach(row=>row.addEventListener("click",()=>preview(row.dataset.path)))}
async function preview(path){$("preview-title").textContent=path;$("preview-content").textContent="Loading…";try{const payload=current.source==="local"?{source:"local",path,token:current.preview_token}:{source:"github",path,url:current.url,branch:current.branch};const r=await fetch(API_BASE+"/api/file",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw Error(d.error);$("preview-content").textContent=d.content}catch(e){$("preview-content").textContent=e.message}}
function renderDependencies(groups){$("dependencies").innerHTML=groups.length?groups.map(g=>'<article class="dep-group"><div class="dep-heading"><div><strong>'+esc(g.manager)+'</strong><small>'+esc(g.file)+'</small></div><span>'+g.count+' packages</span></div>'+(g.warning?'<p class="empty">'+esc(g.warning)+'</p>':g.dependencies.length?'<div class="dep-items">'+g.dependencies.map(d=>'<div class="dep-item"><span>'+esc(d.name)+'</span><small>'+esc(d.version||d.type||"")+'</small></div>').join("")+'</div>':'<p class="empty">No dependencies detected in this manifest.</p>')+'</article>').join(""):'<div class="empty">No supported dependency manifests found.</div>'}
function renderActivity(d){$("commits").innerHTML=(d.commits||[]).length?d.commits.map(c=>'<a class="commit-row" href="'+esc(c.url)+'" target="_blank" rel="noreferrer"><strong>'+esc(c.message)+'</strong><small>'+esc(c.author)+' · '+esc(c.sha)+' · '+esc((c.date||"").slice(0,10))+'</small></a>').join(""):'<div class="empty">Commit history is available for GitHub repositories.</div>';$("contributors").innerHTML=(d.contributors||[]).length?d.contributors.map(c=>'<a class="contributor" href="'+esc(c.url)+'" target="_blank" rel="noreferrer"><img src="'+esc(c.avatar)+'" alt=""><span>'+esc(c.login)+'</span><b>'+c.contributions+'</b></a>').join(""):'<div class="empty">No contributor data available.</div>';$("branches").innerHTML=(d.branches||[]).length?d.branches.map(b=>'<span class="branch-chip">'+esc(b)+'</span>').join(""):'<div class="empty">Branch data unavailable.</div>'}
$("tree-search").addEventListener("input",e=>{const q=e.target.value.toLowerCase();$("file-tree").querySelectorAll(".tree-node").forEach(n=>n.classList.toggle("hidden",q&&!n.textContent.toLowerCase().includes(q)))});
