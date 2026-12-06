"""Shared stylesheet for every direction.

Mobile first, tokens only (no colours, fonts or sizes hard-coded here), spacing only from the 4px scale, logical
properties, motion limited to transform/opacity/clip-path (plus stroke-dashoffset for the art draw-on).

Modern platform features are progressive enhancement: every one of them (color-mix, container queries, :has(),
subgrid, scroll-driven animation, view transitions, @starting-style) sits behind @supports
or on top of a plain declaration, so an older browser gets the same page without the extra polish. All motion is
declared inside prefers-reduced-motion: no-preference; with reduce, nothing moves. content-visibility:auto is left out on purpose:
sections it skips stay blank in full-page screenshots and previews, and on a page of this size it saves nothing.
"""
from __future__ import annotations

BASE = """*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--f-body);font-size:var(--step-0);line-height:1.6;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
h1,h2,p,li,a,figcaption{overflow-wrap:anywhere}
img,svg{display:block;max-width:100%}
img{height:auto}
ul,ol{margin:0;padding:0;list-style:none}
p{margin:0;max-width:var(--measure);text-wrap:pretty}
a{color:var(--link);text-decoration-thickness:.08em;text-underline-offset:.22em;transition:color .2s var(--m-ease)}
a:hover{color:var(--link-hover)}
a:active{opacity:.75}
:focus-visible{outline:3px solid var(--focus);outline-offset:3px}
h1,h2{font-family:var(--f-display);font-weight:var(--h-weight);letter-spacing:var(--h-track);line-height:1.08;margin:0;text-wrap:balance}
h1{font-size:min(var(--h1,var(--step-5)),6rem)}
h2{font-size:var(--step-2);line-height:1.15}
.h1--xl{--h1:var(--step-6)}.h1--l{--h1:var(--step-5)}.h1--m{--h1:var(--step-4)}
.wrap{width:100%;max-width:var(--wrap);margin-inline:auto;padding-inline:var(--gutter)}
.skip{position:absolute;inset-inline-start:var(--s-4);top:-6rem;z-index:10;display:inline-flex;align-items:center;min-height:2.75rem;padding:var(--s-2) var(--s-4);background:var(--ink);color:var(--bg);text-decoration:none}
.skip:focus{top:var(--s-3)}
.hdr--rule{border-bottom:var(--rule-w) solid var(--rule)}
.site{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:var(--s-3) var(--s-5);padding-block:var(--s-5)}
.brand{max-width:none;display:flex;align-items:center;gap:var(--s-3);margin:0;font-family:var(--f-display);font-weight:var(--h-weight);font-size:var(--step-1);letter-spacing:var(--h-track);line-height:1}
.brand svg{width:2rem;height:2rem;flex:none}
.site nav ul{display:flex;flex-wrap:wrap;gap:var(--s-1)}
.site nav a,.foot a{display:inline-flex;align-items:center;min-height:2.75rem;padding-inline:var(--s-3);color:var(--ink);text-decoration:none;font-size:var(--step--1);font-weight:500;transition:color .2s var(--m-ease),background-color .2s var(--m-ease)}
.site nav a:hover,.foot a:hover{color:var(--link);text-decoration:underline;text-underline-offset:.3em}
.hdr--float .site{margin-block-start:var(--s-4);padding:var(--s-2) var(--s-3) var(--s-2) var(--s-5);background:var(--surface);border-radius:999px;box-shadow:var(--shadow-card)}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:2.75rem;padding:var(--s-3) var(--s-6);border:1px solid transparent;border-radius:var(--r-btn);font-family:var(--f-body);font-size:var(--step-0);font-weight:var(--btn-weight);line-height:1.2;text-decoration:none;text-align:center;transition:background-color .2s var(--m-ease),color .2s var(--m-ease),border-color .2s var(--m-ease),transform .2s var(--m-ease)}
.btn--primary{background:var(--fill);color:var(--on-accent)}
.btn--primary:hover{background:var(--fill-hover);color:var(--on-accent);transform:var(--m-lift)}
.btn--ghost{background:transparent;color:var(--ink);border-color:var(--muted)}
.btn--ghost:hover{background:var(--wash);color:var(--ink);border-color:var(--ink)}
.btn:active{transform:translate3d(0,1px,0) scale(.98);opacity:1}
.btn:focus-visible{outline-offset:4px}
.actions{display:flex;flex-wrap:wrap;gap:var(--s-3)}
.hero{padding-block:clamp(var(--s-7),6vw,var(--s-9)) clamp(var(--s-8),7vw,var(--s-10))}
.hero__copy{display:grid;gap:var(--s-5);align-content:start;min-width:0}
.lede{font-size:var(--step-1);line-height:1.45;color:var(--muted);max-width:48ch}
.hero__art{min-width:0}
.art-wrap{overflow:hidden;border-radius:var(--r-frame);background:var(--bg2);aspect-ratio:3/1}
.art-wrap--sq{aspect-ratio:5/4}
.art-wrap svg{width:100%;height:100%}
.frame{margin:0;overflow:hidden;border-radius:var(--r-frame);background:var(--surface);border:var(--bw) solid var(--line);box-shadow:var(--shadow-frame)}
.frame__bar{display:flex;gap:var(--s-2);padding:var(--s-3) var(--s-4);background:var(--bg2);border-bottom:1px solid var(--line)}
.frame__bar span{width:.625rem;height:.625rem;border-radius:50%;background:var(--muted)}
.frame--offset{border:2px solid var(--ink)}
.shot{width:100%;height:auto}
.shot--unk{aspect-ratio:16/10;object-fit:cover;object-position:top}
.hero--stack .hero__copy{max-width:58rem}
.hero--stack .hero__art{margin-block-start:clamp(var(--s-7),5vw,var(--s-9))}
.hero--split .hero__in{display:grid;gap:clamp(var(--s-7),5vw,var(--s-9));align-items:center}
.hero--poster h1{max-width:20ch}
.hero--poster .hero__lower{display:grid;gap:var(--s-5);margin-block-start:clamp(var(--s-6),4vw,var(--s-8));padding-block-start:var(--s-5);border-top:var(--rule-w) solid var(--rule)}
.hero--poster .hero__art{margin-block-start:clamp(var(--s-7),5vw,var(--s-9))}
.hero--tile .hero__in{display:grid;gap:var(--s-4)}
.hero--tile .hero__copy{padding:clamp(var(--s-6),4vw,var(--s-8));background:var(--surface);border-radius:var(--r-card);box-shadow:var(--shadow-card)}
.hero--tile .art-wrap{width:100%;height:100%;min-height:16rem;aspect-ratio:auto;background:var(--tint1)}
.bm{display:flex;flex-wrap:wrap;align-items:center;gap:var(--s-4);margin-block-start:var(--s-4);color:inherit}
.bm__i{width:1.5rem;height:1.5rem;flex:none}
.sec{padding-block:clamp(var(--s-8),7vw,var(--s-10))}
.sec--band{background:var(--bg2)}
.sec__head{margin-block-end:clamp(var(--s-6),4vw,var(--s-8))}
.sec__lede{margin-block-start:var(--s-3);max-width:var(--measure);color:var(--muted)}
.kick{margin-block-end:var(--s-3);font-size:var(--step--1);font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.hd{display:block;margin-block-end:var(--s-2);font-family:var(--f-display);font-weight:var(--h-weight);font-size:var(--step-1);line-height:1.2;letter-spacing:var(--h-track)}
.facts{margin:0;display:grid;gap:var(--s-3)}
.facts>div{display:grid;gap:var(--s-1);max-width:48ch;padding-block-start:var(--s-3);border-top:var(--rule-w) solid var(--rule)}
.facts dt{font-size:var(--step--1);font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.facts dd{margin:0;font-size:var(--step-1);line-height:1.4}
.statement{margin:0;max-width:30ch;font-family:var(--f-display);font-weight:var(--h-weight);letter-spacing:var(--h-track);line-height:1.12;text-wrap:balance}
.st--l{font-size:var(--step-4)}.st--m{font-size:var(--step-3)}
.cols{display:grid;gap:var(--s-7) var(--s-6);grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr))}
.cols>li{border-top:var(--rule-w) solid var(--rule);padding-block-start:var(--s-5);transition:border-color .2s var(--m-ease)}
.cols>li:hover{border-top-color:var(--accent)}
.cols p{font-size:var(--step-0)}
.rl{display:grid;gap:var(--s-6)}
.rl--ruled h2{padding-block-start:var(--s-5)}
.rl__items>li{padding-block:var(--s-5);border-top:var(--rule-w) solid var(--rule);transition:border-color .2s var(--m-ease)}
.rl__items>li:hover{border-top-color:var(--accent)}
.rl__items>li:last-child{border-bottom:1px solid var(--line)}
.rl__items p{font-size:var(--step-1);line-height:1.45}
.rl--long .rl__items p{font-size:var(--step-0);line-height:1.65}
.flow{counter-reset:step;display:grid;gap:var(--s-6)}
.flow>li{position:relative;counter-increment:step;padding-inline-start:var(--s-8);min-height:2.75rem}
.flow>li::before{content:counter(step);position:absolute;inset-block-start:0;inset-inline-start:0;display:grid;place-items:center;width:2.5rem;height:2.5rem;border-radius:50%;background:var(--fill);color:var(--on-accent);font-family:var(--f-display);font-weight:var(--h-weight);font-size:var(--step-0);line-height:1}
.flow>li:not(:last-child)::after{content:"";position:absolute;inset-inline-start:calc(1.25rem - 1px);inset-block-start:calc(2.5rem + var(--s-1));inset-block-end:calc(var(--s-1) - var(--s-6));width:2px;background:var(--line);transform-origin:top}
.ix{display:grid;gap:0 var(--s-8)}
.ix>li{padding-block:var(--s-4);border-top:var(--rule-w) solid var(--rule)}
.bn{display:grid;gap:var(--s-4);grid-template-columns:repeat(6,minmax(0,1fr))}
.bn>li{container:tile/inline-size;grid-column:span 6;min-width:0;padding:clamp(var(--s-5),3vw,var(--s-7));border-radius:var(--r-card);border:var(--bw) solid var(--line);box-shadow:var(--shadow-card);background:var(--surface);color:var(--ink);transition:transform .2s var(--m-ease)}
.bn .t1{background:var(--tint1)}.bn .t2{background:var(--fill);color:var(--on-accent);border-color:var(--fill)}
.bn .t3{background:var(--tint2)}.bn .t4{background:var(--soft)}.bn .t5{background:var(--tint3)}.bn .t6{background:var(--tint4)}
.bn .lead{position:relative;min-height:12rem}
.pip{position:absolute;inset-block-start:var(--s-5);inset-inline-end:var(--s-5);width:2rem;height:2rem}
.bn .lead p{font-family:var(--f-display);font-weight:var(--h-weight);font-size:var(--step-2);line-height:1.2;letter-spacing:var(--h-track);max-width:22ch}
.bn p{font-size:var(--step-0);max-width:none}
.closing{padding-block:clamp(var(--s-8),7vw,var(--s-10));background:var(--fill);color:var(--on-accent)}
.closing__in{display:grid;gap:var(--s-7)}
.closing__name{margin:0 0 var(--s-6);font-family:var(--f-display);font-weight:var(--h-weight);font-size:var(--step-4);line-height:1.1;letter-spacing:var(--h-track);max-width:none;overflow-wrap:anywhere}
.orn{display:none;width:100%;height:auto;opacity:.3}
.closing .btn--primary{background:var(--on-accent);color:var(--fill)}
.closing .btn--primary:hover{background:var(--on-accent);color:var(--fill);transform:var(--m-lift)}
.closing .btn--ghost{color:var(--on-accent);border-color:var(--on-accent)}
.closing .btn--ghost:hover{background:transparent;color:var(--on-accent);border-color:var(--on-accent);transform:var(--m-lift)}
.foot{padding-block:var(--s-6);border-top:1px solid var(--line)}
.foot .wrap{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:var(--s-4) var(--s-8)}
.foot .brand{font-size:var(--step-0)}
.foot ul{display:flex;flex-wrap:wrap;gap:var(--s-1)}
.foot a{color:var(--muted)}
@media(min-width:48rem){
.ix{grid-template-columns:repeat(2,minmax(0,1fr))}
.bn>li{grid-column:span 3}
.bn .s2{grid-column:span 2}.bn .s3{grid-column:span 3}.bn .s4{grid-column:span 4}.bn .s6{grid-column:span 6}
.hero--poster .hero__lower{grid-template-columns:minmax(0,7fr) minmax(0,5fr);align-items:start}
.flow:not(.flow--v){grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:var(--s-5)}
.flow:not(.flow--v)>li{padding-inline-start:0;padding-block-start:calc(2.5rem + var(--s-4))}
.flow:not(.flow--v)>li:not(:last-child)::after{inset-inline-start:calc(2.5rem + var(--s-2));inset-inline-end:calc(var(--s-2) - var(--s-5));inset-block-start:calc(1.25rem - 1px);inset-block-end:auto;width:auto;height:2px;transform-origin:left}
}
@media(min-width:60rem){
.rl{grid-template-columns:minmax(0,4fr) minmax(0,8fr);gap:var(--s-8)}
.rl__head{position:sticky;top:var(--s-6);align-self:start}
.rl--bare>ul{grid-column:2}
.hero--split .hero__in{grid-template-columns:minmax(0,7fr) minmax(0,6fr)}
.hero--tile .hero__in{grid-template-columns:minmax(0,4fr) minmax(0,2fr)}
.hero--tile .hero__in>.hero__art--wide{grid-column:1/-1}
.closing__in{grid-template-columns:minmax(0,7fr) minmax(0,5fr);align-items:center}
.orn{display:block}
}
@media (hover:hover){.bn>li:hover{transform:var(--m-lift)}}
@container tile (min-width:26rem){.bn p{font-size:var(--step-1)}.bn .lead p{font-size:var(--step-3)}}
@supports (color:color-mix(in oklch,red,blue)){:root{--wash:color-mix(in oklch,var(--accent) 9%,var(--bg));--ring:color-mix(in oklch,var(--accent) 38%,transparent)}}
@supports (grid-template-rows:subgrid){.cols{row-gap:0}.cols>li{display:grid;grid-row:span 2;grid-template-rows:subgrid;row-gap:0;padding-block-end:var(--s-7)}}
@supports selector(:has(a)){.sec:has(>.wrap>.statement){padding-block:clamp(var(--s-9),9vw,var(--s-10))}.actions:has(.btn:only-child) .btn{min-width:12rem}}
@media (prefers-contrast:more){:root{--line:var(--muted);--rule:var(--ink)}.btn--ghost{border-color:var(--ink)}a{text-decoration-thickness:.14em}}
@media (forced-colors:active){.btn{border:2px solid ButtonText}.flow>li::before{border:2px solid CanvasText}.art-wrap,.orn{display:none}}
@media (prefers-reduced-motion:no-preference){
@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@keyframes drift{from{transform:translate3d(-1.2%,0,0) scale(1)}to{transform:translate3d(1.2%,-1.5%,0) scale(1.03)}}
@keyframes grow-x{from{transform:scaleX(0)}to{transform:none}}
@keyframes grow-y{from{transform:scaleY(0)}to{transform:none}}
.rv{animation:m-in var(--m-dur) var(--m-ease) both;animation-delay:calc(var(--i,0) * var(--m-stagger))}
.art .dr{stroke-dasharray:1;animation:draw 700ms var(--m-ease) both;animation-delay:calc(var(--k,0) * 40ms)}
.art .drift{transform-box:fill-box;transform-origin:center;animation:drift 30s ease-in-out infinite alternate}
@supports (animation-timeline:view()){
.sec .wrap>*,.closing .wrap>*{animation:m-scroll linear forwards;animation-timeline:view();animation-range:entry 0% entry 40%}@keyframes m-scroll{from{transform:translate3d(0,1.2rem,0)}}
.flow>li:not(:last-child)::after{animation:grow-y linear forwards;animation-timeline:view();animation-range:entry 10% cover 40%}
}
@supports (animation-timeline:view()){@media(min-width:48rem){.flow:not(.flow--v)>li:not(:last-child)::after{animation-name:grow-x}}}
@supports (view-transition-name:none){@view-transition{navigation:auto}}
@supports (transition-behavior:allow-discrete){.hdr--float .site{transition:opacity var(--m-dur) var(--m-ease),transform var(--m-dur) var(--m-ease)}@starting-style{.hdr--float .site{opacity:0;transform:translate3d(0,-.5rem,0)}}}
}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
"""


def stylesheet(direction: dict, grain_url: str) -> str:
    """BASE plus the direction's entrance keyframes (m-in) and, when it has a `grain` token, paper grain behind the content."""
    grain = ""
    if "grain" in direction["tokens"]:
        grain = ("body{position:relative;isolation:isolate}"
                 f'body::before{{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background-image:{grain_url};opacity:var(--grain)}}\n')
    return f"@keyframes m-in{{{direction['motion']['in']}}}\n{BASE}{grain}"
