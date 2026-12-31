// Exercises every render branch against the real embedded JSON without a browser.
const fs=require("node:fs"),assert=require("node:assert/strict"),vm=require("node:vm");
const html=fs.readFileSync(process.argv[2],"utf8");
const code=html.split("<script>")[1].split("</script>")[0];
const nodes={};
const context={document:{getElementById:id=>nodes[id]??=( {innerHTML:"",style:{}} )},assert};
vm.runInNewContext(code+ `
for (key of Object.keys(D.markets)){
    di=-1;change('score');assert(el('content').innerHTML.includes('覆盖率'));
    change('history');
    for(sub of ['strength','monitor','tracking','quiet','fading']){
        datePick(0);datePick(D.markets[key].dates.length-1);
        assert(!/undefined|NaN/.test(el('content').innerHTML));
    }
    for(filter of ['all','miss','quiet','late']){change('audit');assert(el('log').innerHTML.includes('符合条件'))}
    change('cases');
    if(D.conditional)for(const g of new Set(D.conditional.map(x=>x.theme))){selectGroup(g);assert(el('content').innerHTML.includes('触发日'))}
}
key='tdx';query='信息安全';filter='all';change('audit');assert(el('log').innerHTML.includes('2026-12-03'));
`,context);
console.log('All six markets and render states passed.');
