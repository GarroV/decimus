"""The zone screen is used on the move, one-handed: every button can be hit in a 44×44px area around
its centre (the buttons keep their compact look — the extra area is an invisible layer, D749), nothing
overflows sideways at 390px, and the feed keeps only
what the auditor needs now — the checklist, measurements and recommendation sit behind one
«More in this zone» button, «Finish the inspection» lives in the all-zones sheet.

Real `walk.js` renders the pieces; no server. Set WALK_SHOT_DIR to also save a screenshot.
"""

# ruff: noqa: F811, E501
from __future__ import annotations

import os
from pathlib import Path

import pytest
from test_web_walk_ux_browser import STATIC, page  # noqa: F401

from src.web.texts_batch import BATCH_TEXTS
from src.web.texts_walk import WALK_TEXTS

CSS = ("walk-app.css", "walk-hints.css", "walk-batch.css")


def mount(page, lang):
    texts = {k: v[lang] for k, v in {**WALK_TEXTS, **BATCH_TEXTS}.items()}
    for css in CSS:
        page.add_style_tag(path=str(STATIC / css))
    page.evaluate(
        """texts=>{const W=DecimusWalk;
      W.tx=(key,params)=>{let s=texts[key]||key;
        Object.keys(params||{}).forEach(p=>{s=s.split('{'+p+'}').join(params[p])}); return s;};
      const zone=(code,title,previous,recorded)=>({code,title,previous,recorded,unseen:[],unseen_info:[]});
      const prev={code:'X1',level:'D2',text:'Dirty hood filters',again:false};
      W.state.data={state:'active',run_id:'r',key:'k',lang:'ru',sealed:false,unit:'Unit',date:'2026-11-09',
        texts,previous:{date:'2026-10-01',count:1},info:[],
        items:[{code:'X1',q:'Hood filters are clean',label:'Order 1',levels:['D1','D2'],zones:['a'],measure:false}],
        zones:[zone('a','Kitchen',[prev],[{n:1,code:'X1',level:'D1',text:'Grease',zone:'a',photos:[],repeat:false}]),
               zone('b','Hall',[],[]),zone('c','Storage',[],[])]};
      W.state.marks={z:[],f:[]}; W.state.open='a';
      W.sheet={open(){},isOpen:()=>false,close(){}}; W.finish={ask(){}}; W.batch={open(){}};
      W.unseenBlock=()=>null; W.hints={afterRender(){},decorateChecklist(){}};
      Object.assign(W.tg||(W.tg={}),{ready(){},expand(){},onEvent(){},isVersionAtLeast:()=>false});
    }""",
        texts,
    )
    # Match walk.html: renderTop uses the real app's preview and cancellation controls.
    page.add_script_tag(path=str(STATIC / "walk-app.js"))
    page.add_script_tag(path=str(STATIC / "walk-unseen.js"))
    source = (
        (STATIC / "walk.js")
        .read_text()
        .replace(
            "  theme();\n  load();\n})();",
            "  W.qaZone={top:renderTop,sw:renderSwitch,stage:renderStage,dock:renderDock,sheet:renderZonesSheet};\n})();",
        )
    )
    page.add_script_tag(content=source)
    page.evaluate("""()=>{const W=DecimusWalk,q=W.qaZone,zs=W.state.data.zones,z=zs[0],r=document.getElementById('walk');
      document.body.className='walk'; r.className='walk__root';
      r.appendChild(q.top(zs)); r.appendChild(q.sw(zs,z)); r.appendChild(q.stage(z)); r.appendChild(q.dock(z));
      q.sheet(zs,z);}""")


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_zone_screen_tap_targets_and_feed(page, lang):
    mount(page, lang)
    page.locator(".walk-more > .walk-cl__head").click()
    page.wait_for_timeout(400)
    got = page.evaluate("""()=>{
      const small=[], NEED=44;
      // The tap area, not the painted size: a point at the edge of the 44×44 box around the centre
      // must land on the button (or something inside it).
      document.querySelectorAll('#walk button, #walk-zones-sheet button').forEach(b=>{
        const r=b.getBoundingClientRect(); if(!r.width||!r.height) return;
        if(b.closest('.walk-zsheet__scrim')) return;
        b.scrollIntoView({block:'center'});
        const q=b.getBoundingClientRect(), cx=q.left+q.width/2, cy=q.top+q.height/2, h=NEED/2-2;
        const miss=[[0,-h],[0,h],[-h,0],[h,0]].filter(([dx,dy])=>{
          const x=cx+dx, y=cy+dy; if(x<0||y<0||x>innerWidth||y>innerHeight) return false;
          const hit=document.elementFromPoint(x,y);
          // Hitting a neighbouring button is fine (two controls closer than 8px cannot both own
          // 44px); hitting anything else — a dead zone — is not.
          return !(hit&&(b===hit||b.contains(hit)||hit.closest('button')));});
        if(miss.length) small.push([b.className,Math.round(q.width),Math.round(q.height),miss.map(([dx,dy])=>{const e=document.elementFromPoint(cx+dx,cy+dy);return dx+','+dy+'->'+(e&&e.className)})]);
      });
      const more=document.querySelectorAll('.walk-more > .walk-cl__head');
      const feed=[...document.querySelectorAll('.walk-stage > *')].map(n=>n.className);
      return {small, more:more.length, moreText:more[0]&&more[0].textContent,
        feed, finishInStage:!!document.querySelector('.walk-stage .walk-link--quiet'),
        finishInSheet:!!document.querySelector('#walk-zones-sheet .walk-zsheet__finish'),
        overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth};}""")
    assert got["small"] == [], "tap area too small:\n" + "\n".join(map(str, got["small"]))
    assert got["more"] == 1 and got["moreText"].startswith(
        "Ещё в зоне" if lang == "ru" else "More in this zone"
    ), got
    assert not got["finishInStage"] and got["finishInSheet"], got
    assert not got["overflow"], "no horizontal scroll at 390px"
    shots = os.environ.get("WALK_SHOT_DIR")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=f"{shots}/zone-{lang}.png", full_page=True)


# Existing controls keep their compact painted sizes at 390×844 (measured in Golos Text).
# The dock has its own fit and touch-target checks.
MAIN_SIZES = {
    ".walk-prevline.is-attention": (320, 26),
    ".walk-switch__arrow--top": (40, 32),
    ".walk-switch__main": (358, 50),
    ".walk-fix": (138, 40),
}


@pytest.mark.parametrize("lang", ["ru"])
def test_painted_sizes_stay_as_on_main(page, lang):
    mount(page, lang)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    got = page.evaluate(
        """sel=>Object.fromEntries(sel.map(s=>{const e=document.querySelector(s);
          if(!e) return [s,null]; const r=e.getBoundingClientRect();
          return [s,[Math.round(r.width),Math.round(r.height)]];}))""",
        list(MAIN_SIZES),
    )
    bad = []
    for sel, (w, h) in MAIN_SIZES.items():
        if got[sel] is None:
            bad.append(f"{sel}: not rendered")
            continue
        # ±1px: text antialiasing rounds differently on macOS and Linux.
        if (w is not None and abs(got[sel][0] - w) > 1) or (
            h is not None and abs(got[sel][1] - h) > 1
        ):
            bad.append(f"{sel}: painted {got[sel]}, main {(w, h)}")
    assert not bad, "painted size differs from main:\n" + "\n".join(bad)
