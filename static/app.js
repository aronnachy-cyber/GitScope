const $ = (id) => document.getElementById(id);
let current = null;
document.querySelectorAll(".tab").forEach(tab => tab.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t === tab));
  $("github-form").classList.toggle("hidden", tab.dataset.tab !== "github");
  $("local-form").classList.toggle("hidden", tab.dataset.tab !== "local");
  $("status").textContent = "";
}));
function fmtBytes(n){if(!n)return "0 B";const u=["B","KB","MB","GB"];let i=0;while(n>=1024&&i<u.length-1){n/=1024;i++}return n.toFixed(i?1:0)+" "+u[i]}
function setStatus(msg){$("status").textContent=msg}
async function analyze(url, file){
  setStatus("Scanning repository…");
  $("workspace").classList.add("hidden");
  try{
    let response;
    if(file){const fd=new FormData();fd.append("archive",file);response=await fetch("/api/analyze/zip",{method:"POST",body:fd})}
    else response=await fetch("/api/analyze/github",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Analysis failed.");
    current={...data,url};render(data);setStatus("");
  }catch(e){setStatus(e.message)}
}
$("github-form").addEventListener("submit",e=>{e.preventDefault();analyze($("repo-url").value.trim(),null)});
$("local-form").addEventListener("submit",e=>{e.preventDefault();const f=$("zip-file").files[0];if(f)analyze(null,f)});
function render(data){
  $("workspace").classList.remove("hidden");
  $("repo-name").textContent=data.repo;
  $("repo-description").textContent=data.description||"";
  $("file-count").textContent=data.file_count.toLocaleString();
  $("folder-count").textContent=data.folder_count.toLocaleString();
  $("repo-size").textContent=fmtBytes(data.total_bytes);
  $("branch-name").textContent=data.branch||"—";
  $("repo-stars").textContent=data.stars!=null?data.stars.toLocaleString()+" stars":data.source==="local"?"Local archive":"";
  const link=$("repo-link");if(data.github_url){link.href=data.github_url;link.classList.remove("hidden")}else link.classList.add("hidden");
  renderTree(data.files);
  const max=Math.max(1,...data.languages.map(x=>x.files));
  $("languages").innerHTML=data.languages.length?data.languages.map(x=>'<div class="lang-row"><span>'+esc(x.name)+'</span><div class="bar"><i style="width:'+(x.files/max*100)+'%"></i></div><b>'+x.files+'</b></div>').join(""):'<div class="empty">No recognized source languages.</div>';
  $("largest").innerHTML=data.largest.length?data.largest.map(x=>'<div class="largest-row"><span>'+esc(x.path)+'</span><small>'+fmtBytes(x.size)+'</small></div>').join(""):'<div class="empty">No files found.</div>';
}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function renderTree(files){
  const root={};
  files.forEach(f=>{let node=root;const parts=f.path.split("/");parts.forEach((part,i)=>{node[part]??={_children:{},_file:null};if(i===parts.length-1)node[part]._file=f;node=node[part]._children})});
  function make(obj,depth=0){return Object.entries(obj).sort((a,b)=>{const ad=!!Object.keys(a[1]._children).length,bd=!!Object.keys(b[1]._children).length;return ad===bd?a[0].localeCompare(b[0]):ad?-1:1}).map(([name,item])=>{const folder=Object.keys(item._children).length>0;const path=item._file?.path||name;return '<div class="tree-node"><div class="tree-row" '+(folder?'data-folder="1"':'data-path="'+esc(item._file.path)+'"')+'><span class="tree-icon">'+(folder?'▸':'◇')+'</span><span class="tree-name">'+esc(name)+'</span>'+(item._file?'<span class="tree-size">'+fmtBytes(item._file.size)+'</span>':'')+'</div>'+(folder?'<div class="tree-children">'+make(item._children,depth+1)+'</div>':'')+'</div>'}).join("")}
  $("file-tree").innerHTML=files.length?make(root):'<div class="empty">No files to display.</div>';
  $("file-tree").querySelectorAll('[data-folder]').forEach(row=>row.addEventListener("click",()=>{const child=row.nextElementSibling;child.classList.toggle("hidden");row.querySelector(".tree-icon").textContent=child.classList.contains("hidden")?"▸":"▾"}));
  $("file-tree").querySelectorAll("[data-path]").forEach(row=>row.addEventListener("click",()=>preview(row.dataset.path)));
}
async function preview(path){
  $("preview-title").textContent=path;
  $("preview-content").textContent="Loading…";
  if(current.source==="local"){$("preview-content").textContent="Preview for local ZIP files is coming soon. The repository structure and statistics are available above.";return}
  try{
    const r=await fetch("/api/file",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({source:"github",path,url:current.url,branch:current.branch})});
    const d=await r.json();if(!r.ok)throw new Error(d.error);$("preview-content").textContent=d.content;
  }catch(e){$("preview-content").textContent=e.message}
}
$("tree-search").addEventListener("input",e=>{const q=e.target.value.toLowerCase();$("file-tree").querySelectorAll(".tree-node").forEach(n=>{n.classList.toggle("hidden",q&&!n.textContent.toLowerCase().includes(q))})});
