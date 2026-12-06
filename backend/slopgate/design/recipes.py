"""Motion recipes and page layouts for design_brief.

Every recipe is real, working CSS (and a few lines of vanilla JS where CSS cannot do it). Rules every recipe keeps,
because Polira's own design lint checks them:
- all movement sits inside @media (prefers-reduced-motion: no-preference); JS returns early on `reduce`;
- only transform, opacity, clip-path, filter or stroke-dashoffset move; one-shot durations stay in 150-700 ms;
- scroll-driven animation and View Transitions sit inside @supports, so older browsers get the static page;
- no bounce/elastic easing; `loop: True` marks an endless ambient animation (a page gets at most one).
Tokens used: --d-fast, --d-base, --d-slow (durations), --e-out, --e-inout (easings), --accent, --ink.
"""
from __future__ import annotations

NOMO = "@media (prefers-reduced-motion:no-preference){"
REDUCE_JS = "matchMedia('(prefers-reduced-motion: reduce)').matches"

RECIPES: dict[str, dict] = {
    # ---- entrances (the hero gets one)
    "stagger-rise": {"name": "Hero stagger rise", "use": 'Hero children get class="rv" and style="--i:0", "--i:1", "--i:2"...',
                     "css": NOMO + ".rv{animation:rise var(--d-slow) var(--e-out) both;animation-delay:calc(var(--i,0)*70ms)}"
                                   "@keyframes rise{from{opacity:0;transform:translate3d(0,1rem,0)}}}"},
    "stagger-wipe": {"name": "Hero edge wipe", "use": 'Hero children get class="rv" and style="--i:0", "--i:1"...; each wipes in from its left edge.',
                     "css": NOMO + ".rv{animation:wipe var(--d-base) var(--e-inout) both;animation-delay:calc(var(--i,0)*60ms)}"
                                   "@keyframes wipe{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(-.5em)}}}"},
    "stagger-steps": {"name": "Hero stepped pop", "use": 'Hero children get class="rv" and style="--i:0", "--i:1"...; moves in hard steps, no easing.',
                      "css": NOMO + ".rv{animation:pop var(--d-base) steps(3,end) both;animation-delay:calc(var(--i,0)*90ms)}"
                                    "@keyframes pop{from{opacity:0;transform:translate3d(0,8px,0)}}}"},
    "stagger-fade": {"name": "Hero stagger fade", "use": 'Hero children get class="rv" and style="--i:0", "--i:1"...; opacity only, nothing moves.',
                     "css": NOMO + ".rv{animation:fade var(--d-slow) var(--e-out) both;animation-delay:calc(var(--i,0)*90ms)}"
                                   "@keyframes fade{from{opacity:0}}}"},
    "type-on": {"name": "Typed headline", "use": 'One-line h1 with class="type"; set steps() to its character count. Pair with .rv on the rest of the hero.',
                "css": NOMO + ".type{animation:type 700ms steps(28,end) both}@keyframes type{from{clip-path:inset(0 100% 0 0)}}"
                              ".rv{animation:rise var(--d-slow) var(--e-out) both;animation-delay:calc(var(--i,0)*70ms)}"
                              "@keyframes rise{from{opacity:0;transform:translate3d(0,1rem,0)}}}"},
    "flicker-on": {"name": "Neon warm-up", "use": 'class="tube" on the h1 only (display type); class="rv" style="--i:n" on the other hero children.',
                   "css": ".tube{text-shadow:0 0 .06em currentColor,0 0 .4em var(--accent)}" + NOMO +
                          ".tube{animation:warm 600ms linear both}@keyframes warm{0%{opacity:0}20%{opacity:.8}30%{opacity:.25}55%{opacity:.9}65%{opacity:.5}100%{opacity:1}}"
                          ".rv{animation:rise var(--d-slow) var(--e-out) both;animation-delay:calc(var(--i,0)*70ms + 300ms)}"
                          "@keyframes rise{from{opacity:0;transform:translate3d(0,1rem,0)}}}"},
    # ---- scroll and navigation
    "scroll-reveal": {"name": "Scroll reveal", "use": "Applies to every direct child of a section in main; nothing to add in HTML.",
                      "css": NOMO + "@supports (animation-timeline:view()){main section>*{animation:reveal linear forwards;animation-timeline:view();"
                                    "animation-range:entry 0% entry 40%}@keyframes reveal{from{opacity:0;transform:translate3d(0,1.5rem,0)}}}}"},
    "unveil": {"name": "Image unveil", "use": 'class="unveil" on images or framed art; they open top-down as they scroll in.',
               "css": NOMO + "@supports (animation-timeline:view()){.unveil{animation:unveil linear forwards;animation-timeline:view();"
                             "animation-range:entry 10% cover 35%}@keyframes unveil{from{clip-path:inset(0 0 100% 0)}to{clip-path:inset(0)}}}}"},
    "scroll-progress": {"name": "Scroll progress bar", "use": '<div class="progress" aria-hidden="true"></div> as the first child of body; for pixel styles use steps(12) instead of linear.',
                        "css": ".progress{position:fixed;inset-inline:0;top:0;height:4px;background:var(--accent);transform-origin:0 50%;transform:scaleX(0);z-index:10}"
                               + NOMO + "@supports (animation-timeline:scroll()){.progress{animation:grow linear both;animation-timeline:scroll(root)}"
                               "@keyframes grow{to{transform:scaleX(1)}}}}"},
    "view-transition": {"name": "View Transitions", "use": 'Cross-page: nothing to add. Same page: wrap DOM updates in go(() => ...); give a moving element style="--vt:item-7" and class="vt".',
                        "css": NOMO + "@supports (view-transition-name:none){@view-transition{navigation:auto}"
                                      "::view-transition-group(*){animation-duration:var(--d-base);animation-timing-function:var(--e-out)}"
                                      ".vt{view-transition-name:var(--vt)}}}",
                        "js": "function go(update){if(!document.startViewTransition||" + REDUCE_JS + ")return update();document.startViewTransition(update)}"},
    "misregister": {"name": "Riso registration", "use": 'The second ink layer of the art has class="plate2"; it slides into near-register as it scrolls in.',
                    "css": ".plate2{mix-blend-mode:multiply;transform:translate3d(3px,2px,0)}" + NOMO +
                           "@supports (animation-timeline:view()){.plate2{animation:register linear both;animation-timeline:view();animation-range:entry 0% cover 40%}"
                           "@keyframes register{from{transform:translate3d(14px,9px,0)}to{transform:translate3d(3px,2px,0)}}}}"},
    # ---- interaction
    "hop": {"name": "Sprite hop", "use": 'Cards have class="card" and the sprite inside has class="sprite".',
            "css": ".sprite{image-rendering:pixelated;shape-rendering:crispEdges}" + NOMO +
                   ".card:hover .sprite,.card:focus-within .sprite{animation:hop 300ms steps(2,end) 2}@keyframes hop{50%{transform:translate3d(0,-4px,0)}}}"},
    "reel-spin": {"name": "Cassette reels", "use": 'The art\'s reels have class="reel" (the brief\'s cassette already does). Toggle data-playing on the wrapper from the audio element.',
                  "loop": True, "css": ".reel{transform-box:fill-box;transform-origin:center}" + NOMO +
                         "[data-playing] .reel{animation:reel-spin 2.4s linear infinite}@keyframes reel-spin{to{transform:rotate(1turn)}}}",
                  "js": "const deck=document.querySelector('.deck'),audio=document.querySelector('audio');"
                        "audio.addEventListener('play',()=>deck.setAttribute('data-playing',''));"
                        "audio.addEventListener('pause',()=>deck.removeAttribute('data-playing'));"},
    "vu-meter": {"name": "VU meter", "use": '<span class="vu" aria-hidden="true"><i style="--k:0"></i><i style="--k:1"></i>...</span> inside the [data-playing] wrapper.', "loop": True,
                 "css": ".vu{display:inline-flex;gap:4px;align-items:end;height:2rem}.vu i{width:4px;height:100%;background:var(--accent);transform:scaleY(.25);transform-origin:bottom}"
                        + NOMO + "[data-playing] .vu i{animation:vu 800ms ease-in-out infinite alternate;animation-delay:calc(var(--k,0)*-130ms)}@keyframes vu{to{transform:scaleY(1)}}}"},
    "draw-on": {"name": "Line draw-on", "use": 'class="draw" on the SVG; stroked shapes carry pathLength="1" and style="--k:n" (the brief\'s art already does).',
                "css": NOMO + ".draw [pathLength]{stroke-dasharray:1;stroke-dashoffset:1;animation:draw 700ms var(--e-out) forwards;"
                              "animation-delay:calc(var(--k,0)*60ms)}@keyframes draw{to{stroke-dashoffset:0}}}"},
    "count-up": {"name": "Count-up figures", "use": 'Write the real final number in the HTML: <span data-count="1280">1,280</span>. Never animate an invented number.',
                 "css": "[data-count]{font-variant-numeric:tabular-nums}",
                 "js": "if(!" + REDUCE_JS + "&&'IntersectionObserver' in window)document.querySelectorAll('[data-count]').forEach(el=>{"
                       "const end=Number(el.dataset.count);const io=new IntersectionObserver(([e])=>{if(!e.isIntersecting)return;io.disconnect();"
                       "const t0=performance.now();const tick=t=>{const k=Math.min(1,(t-t0)/600);el.textContent=Math.round(end*(1-(1-k)**3)).toLocaleString();"
                       "if(k<1)requestAnimationFrame(tick)};requestAnimationFrame(tick)});io.observe(el)});"},
    "press": {"name": "Hard press", "use": 'Buttons with class="btn".',
              "css": ".btn{box-shadow:4px 4px 0 var(--ink)}.btn:hover{transform:translate3d(-2px,-2px,0);box-shadow:6px 6px 0 var(--ink)}"
                     ".btn:active{transform:translate3d(4px,4px,0);box-shadow:0 0 0 var(--ink)}"
                     + NOMO + ".btn{transition:transform 160ms var(--e-out),box-shadow 160ms var(--e-out)}}"},
    "squash": {"name": "Soft squash", "use": 'Buttons with class="btn".',
               "css": ".btn:hover{transform:translate3d(0,-2px,0)}.btn:active{transform:scale(.95)}"
                      + NOMO + ".btn{transition:transform var(--d-fast) var(--e-out)}}"},
    "lift": {"name": "Card lift", "use": 'class="lift" on cards or rows that link somewhere.',
             "css": ".lift:hover,.lift:focus-within{transform:translate3d(0,-4px,0)}" + NOMO + ".lift{transition:transform var(--d-fast) var(--e-out)}}"},
    "shine": {"name": "Sheen sweep", "use": 'class="shine" on the main action or a framed image.',
              "css": ".shine{position:relative;overflow:hidden;isolation:isolate}.shine::after{content:\"\";position:absolute;inset:0;pointer-events:none;"
                     "background:linear-gradient(105deg,transparent 35%,rgb(255 255 255/.4) 50%,transparent 65%);transform:translate3d(-101%,0,0)}"
                     + NOMO + ".shine:hover::after,.shine:focus-visible::after{transform:translate3d(101%,0,0);transition:transform 600ms var(--e-out)}}"},
    "tilt": {"name": "Pointer tilt", "use": 'data-tilt on the hero art or card; fine pointers only.',
             "css": NOMO + "[data-tilt]{transition:transform var(--d-fast) var(--e-out)}}",
             "js": "if(!" + REDUCE_JS + "&&matchMedia('(pointer: fine)').matches)document.querySelectorAll('[data-tilt]').forEach(el=>{"
                   "el.addEventListener('pointermove',e=>{const r=el.getBoundingClientRect(),x=(e.clientX-r.left)/r.width-.5,y=(e.clientY-r.top)/r.height-.5;"
                   "el.style.transform=`perspective(900px) rotateX(${(-y*6).toFixed(2)}deg) rotateY(${(x*8).toFixed(2)}deg)`});"
                   "el.addEventListener('pointerleave',()=>{el.style.transform=''})});"},
    "jitter": {"name": "Signal jitter", "use": 'class="jit" on the headline or a card; a 300ms stepped jolt on hover or focus, then still.',
               "css": NOMO + ".jit:hover,.jit:focus-visible{animation:jitter 300ms steps(1,end)}@keyframes jitter{20%{transform:translate3d(-2px,1px,0)}"
                             "40%{transform:translate3d(2px,-1px,0)}60%{transform:translate3d(-1px,-1px,0)}80%{transform:translate3d(1px,1px,0)}}}"},
    "underline-grow": {"name": "Growing underline", "use": 'class="u" on nav and inline links; aria-current="page" keeps it full.',
                       "css": ".u{position:relative;text-decoration:none}.u::after{content:\"\";position:absolute;inset-inline:0;bottom:-2px;height:2px;"
                              "background:currentColor;transform:scaleX(.3);transform-origin:0 50%}.u:hover::after,.u:focus-visible::after,.u[aria-current]::after{transform:scaleX(1)}"
                              + NOMO + ".u::after{transition:transform var(--d-base) var(--e-out)}}"},
    # ---- ambient loops (a page keeps at most one)
    "drift": {"name": "Ambient drift", "use": 'class="drift" on ONE decorative element (the art or a group inside it).', "loop": True,
              "css": NOMO + ".drift{animation:drift 24s ease-in-out infinite alternate}@keyframes drift{to{transform:translate3d(1.5%,-2%,0) rotate(2deg)}}}"},
    "sparkle": {"name": "Sparkle twinkle", "use": 'Sparkle shapes in the art have class="spk" and style="--k:n" (the brief\'s art already does).', "loop": True,
                "css": ".spk{transform-box:fill-box;transform-origin:center}" + NOMO +
                       ".spk{animation:twinkle 2.4s ease-in-out infinite alternate;animation-delay:calc(var(--k,0)*-400ms)}@keyframes twinkle{from{opacity:.35;transform:scale(.6)}}}"},
    "cursor-blink": {"name": "Block cursor", "use": '<span class="cursor" aria-hidden="true"></span> right after the h1 text; pair with .rv on the hero.', "loop": True,
                     "css": ".cursor{display:inline-block;width:.55em;height:.9em;background:var(--accent);vertical-align:-.08em;margin-inline-start:.1em}" + NOMO +
                            ":is(.cursor,.blink){animation:blink 1.1s steps(1,end) infinite}@keyframes blink{50%{opacity:0}}}"},
    "scanline-roll": {"name": "Scanlines", "use": 'class="scan" on the hero panel; static scanlines plus one slow rolling bar.', "loop": True,
                      "css": ".scan{position:relative;overflow:hidden}.scan::after{content:\"\";position:absolute;inset:0;pointer-events:none;"
                             "background:repeating-linear-gradient(0deg,rgb(0 0 0/.16) 0 1px,transparent 1px 3px)}" + NOMO +
                             ".scan::before{content:\"\";position:absolute;inset-inline:0;top:0;height:30%;pointer-events:none;"
                             "background:linear-gradient(transparent,rgb(255 255 255/.05),transparent);animation:roll 7s linear infinite}"
                             "@keyframes roll{from{transform:translate3d(0,-100%,0)}to{transform:translate3d(0,340%,0)}}}"},
}

ENTRANCES = ("stagger-rise", "stagger-wipe", "stagger-steps", "stagger-fade", "type-on", "flicker-on")

PAGES = ("landing", "app", "dashboard", "portfolio", "store", "docs")

# page -> archetypes (key, name, hero/shell note) and the ordered sections (name, composition note).
# Archetype order is part of the seed format: append only.
LAYOUTS: dict[str, dict] = {
    "landing": {
        "archetypes": [
            ("split-poster", "split poster", "7/5 asymmetric grid: the headline flush-left in the wide column, the art bleeding off the right edge, one action under the headline."),
            ("editorial-column", "editorial column", "Headline across 9 of 12 columns, a short deck in a narrow column under it, the art as a full-width band below."),
            ("art-band", "art band", "A full-bleed band of the SVG art on top; the headline sits on a solid panel overlapping the band's lower edge."),
            ("bento-lead", "bento with a lead tile", "The hero is a 2x2 lead tile (headline + action) beside three smaller tiles of different sizes with real details."),
            ("stacked-type", "stacked type", "The headline set huge over 2-3 lines filling the width; the art tucked into the gap at the end of a line."),
            ("corner-stage", "corner stage", "The art is the stage (large, centre-right); the headline sits top-left, the action bottom-left. Never a centred headline."),
        ],
        "sections": [("Header", "wordmark left, 3-5 real nav links, one action right; skip link first"),
                     ("Hero", "{hero}"),
                     ("Proof", "what it does, shown: a real screenshot or demo, or the brief's art with a two-line caption; no logos you do not have"),
                     ("Details", "3-5 real points as a ruled list or unequal tiles (one lead tile twice the size); never three identical cards"),
                     ("Specifics", "the concrete facts (price, hours, specs, steps) as a table or definition list"),
                     ("Close", "one sentence and the primary action again, set off-centre"),
                     ("Footer", "real links only, contact, legal; 14px or larger")]},
    "portfolio": {
        "archetypes": [
            ("index-list", "index list", "Project titles as a huge typographic list; hovering a row shows its image in a fixed preview slot."),
            ("filmstrip", "filmstrip", "A horizontal scroll-snap row of projects at different widths, the name and role pinned top-left."),
            ("editorial-column", "editorial column", "One strong text column offset left with the intro; work below as alternating wide and narrow figures."),
            ("offset-grid", "offset grid", "Two columns with a vertical offset, each project sized by importance; captions under every image."),
            ("stacked-type", "stacked type", "Your name or role set huge across the width; projects start immediately under it."),
        ],
        "sections": [("Header", "name left, Work / About / Contact"), ("Intro", "{hero}"),
                     ("Work", "each project: title, year, role, one real sentence; vary the sizes"),
                     ("Case", "one project in depth: the problem, what you did, the result in real words"),
                     ("About", "short and true; one photo if you have it"), ("Contact", "a real email link and real profiles")]},
    "store": {
        "archetypes": [
            ("lead-catalogue", "lead catalogue", "The catalogue opens with one lead product spanning two columns and two rows; the rest in mixed sizes."),
            ("shelf-rows", "shelves", "Each category is a horizontal scroll-snap shelf whose first item is twice the size."),
            ("lookbook", "lookbook", "Alternating full-width image and text bands; products appear inside the story."),
            ("counter", "counter", "Product detail first: the hero IS the page of the best product, with the catalogue below."),
        ],
        "sections": [("Header", "search, categories, cart with the real count"), ("Hero", "{hero}"),
                     ("Catalogue", "real names and prices; tabular figures; one clear add-to-cart per item"),
                     ("Product detail", "gallery, facts as a definition list, sizes as radio buttons, one Add to cart"),
                     ("Policies", "real shipping and returns text; no invented reviews or ratings"), ("Footer", "contact, legal, real links")]},
    "app": {
        "archetypes": [
            ("rail-canvas", "rail and canvas", "A narrow labelled rail on the left; the main canvas uses the rest. No card inside a card."),
            ("list-detail", "list and detail", "A dense list on the left, the selected item on the right; a View Transition between items."),
            ("command-first", "command first", "A large command or search field is the home screen; results and recent items below."),
            ("focus-single", "focus mode", "One task in a 60ch column; tools live in a slide-over drawer."),
        ],
        "sections": [("Shell", "{hero}"), ("Main view", "the main task with real empty, loading and error states"),
                     ("Detail", "the selected item; edits save visibly"), ("Search / command", "keyboard-first, Cmd/Ctrl+K"),
                     ("Settings", "every input has a visible label"), ("Empty state", "one sentence and one action, plus the brief's art")]},
    "dashboard": {
        "archetypes": [
            ("headline-metric", "headline metric", "One big real figure with a sentence of context, then a dense table. No row of four identical stat cards."),
            ("split-rail", "split rail", "Filters in a left rail; the chart and the table stacked on the right."),
            ("newsroom", "newsroom grid", "Unequal panels like a front page: the lead chart across 8 columns, briefs in 4."),
            ("timeline-first", "timeline first", "A time-ordered stream of real events, the figures in a sticky side panel."),
        ],
        "sections": [("Top bar", "title, date range, one primary action"), ("Key figure", "{hero}"),
                     ("Main chart", "one chart, labelled axes, real data, a text summary for screen readers"),
                     ("Table", "sortable, tabular figures, numbers right-aligned"), ("Activity", "time-stamped real items"),
                     ("States", "designed empty, loading and error states")]},
    "docs": {
        "archetypes": [
            ("three-pane", "three panes", "Nav left, content centre (70ch), on-page contents right; the current item marked in each."),
            ("split-example", "split example", "Prose left, code in a sticky right column aligned to each step."),
            ("index-home", "index home", "The docs home is a large typographic index of guides grouped by task."),
            ("single-column", "single column", "One 70ch column; nav in a top drawer, contents inline at the top."),
        ],
        "sections": [("Header", "product, version, search"), ("Shell", "{hero}"),
                     ("Content", "h1, a one-paragraph intro, h2 steps, code blocks with copy buttons"),
                     ("On-page contents", "sticky; the current heading marked"), ("Prev / next", "real page titles, not just arrows"),
                     ("Footer", "edit link, version, licence")]},
}
