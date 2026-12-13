import fs from 'node:fs';
const tex=s=>String(s).replace(/[\\{}$&#%_^~]/g,c=>({
 '\\':'\\textbackslash{}','{':'\\{','}':'\\}','$':'\\$','&':'\\&','#':'\\#','%':'\\%','_':'\\_','^':'\\textasciicircum{}','~':'\\textasciitilde{}'
})[c]);
const ident=s=>'\\texttt{'+tex(s).replace(/\\_/g,'\\_\\allowbreak{}').replace(/([a-z])([A-Z])/g,'$1\\allowbreak{}$2')+'}';
const url=u=>'\\url{'+u+'}';
function table(spec,header,rows){
 return ['{\\small','\\begin{longtable}{'+spec+'}',
 '\\rowcolor{pale}'+header.join(' & ')+' \\\\ \\hline','\\endfirsthead',
 '\\rowcolor{pale}'+header.join(' & ')+' \\\\ \\hline','\\endhead',
 ...rows.map(r=>r.join(' & ')+' \\\\ \\hline'),
 '\\end{longtable}','}'].join('\n');
}
export function makeDocument(m,sources,manifest){
 const template=fs.readFileSync(new URL('./ontologi_template.tex',import.meta.url),'utf8');
 const data={
  COUNTS:m.classes.length+' kelas • '+manifest.counts.entities+' entitas • '+manifest.counts.claims+' klaim',
  TOTALS:manifest.counts.nodes+' simpul dan '+manifest.counts.relationships+' relasi, termasuk '+manifest.counts.claims+' relasi semantik berprovenans',
  CLASSES:table('P{32mm}P{29mm}P{99mm}',['Kelas','Induk','Definisi'],m.classes.map(([c,p,d])=>[ident(c),p?ident(p):'--',tex(d)])),
  SEMANTIC:table('P{43mm}P{24mm}P{24mm}P{66mm}',['Relasi','Domain','Range','Makna'],m.semanticRelations.map(([r,d,g,t])=>[ident(r),ident(d),ident(g),tex(t)])),
  PROVENANCE:table('P{40mm}P{25mm}P{25mm}P{67mm}',['Relasi','Domain','Range','Makna'],m.provenanceRelations.map(([r,d,g,t])=>[ident(r),ident(d),ident(g),tex(t)])),
  PROPERTIES:table('P{25mm}P{48mm}P{28mm}P{56mm}',['Pemilik','Properti','Tipe / aturan','Makna'],m.propertyDefinitions.map(([c,p,t,rule,d])=>[tex(c),p.split(', ').map(ident).join(', '),tex(t)+'; '+tex(rule),tex(d)])),
  SOURCES:sources.flatMap(s=>[
   '\\subsection*{'+tex(s.source_id)+'}',
   tex(s.bibliography)+' '+url(s.url),
   '{\\small\\textbf{Akses:} '+tex(s.access_note)+'}',
   ...(s.metadata_crosscheck_urls||[]).map(u=>'{\\small Pemeriksaan metadata tambahan: '+url(u)+'}'),''
  ]).join('\n'),
  TECH:m.technicalSources.map(([id,c,u])=>'\\textbf{'+id+'}. '+tex(c)+' '+url(u)+' Diakses 30 Oktober 2026.\\par').join('\n')
 };
 return template.replace(/@@([A-Z]+)@@/g,(_,key)=>{if(!(key in data))throw Error('Missing document token '+key);return data[key];});
}
