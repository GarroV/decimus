import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { focusSchema } from "../../domain/schemas";
import { translate } from "../../i18n";
import { KeyPoints } from "./KeyPoints";
import { FocusChecks } from "./FocusChecks";

const context=vi.hoisted(()=>({session:{}}));
vi.mock("../../session/SessionProvider",()=>({useSession:()=>context.session}));
vi.mock("../../shared/useNav",()=>({useNav:()=>({openEditor:vi.fn()})}));
vi.mock("../../i18n",async importOriginal=>{
  const original=await importOriginal<typeof import("../../i18n")>();
  return {...original,useI18n:()=>({lang:"en",t:(key:Parameters<typeof original.translate>[1],params?:Parameters<typeof original.translate>[2])=>original.translate("en",key,params)})};
});
const focus=focusSchema.parse({run_id:"run",revision:"r1",enabled:true,required_pending:1,checks:[{id:"oven",zone:"kitchen",title:"Oven exterior",item_codes:["OVEN"],zones:["kitchen","service"],required:true,requires_photo:true,kind:"info",status:"pending",terminal:false}]});
function session(mode:"normal"|"true",saved=false) {
  context.session={method:"current",state:{run:{mode,records:[]}},index:{items:[]},focus:saved?{...focus,required_pending:0,checks:focus.checks.map(check=>({...check,status:"recorded",terminal:true,photos:[{id:"photo",ref:"owned.jpg",data:"/api/current/photo/owned.jpg"}]}))}:focus,focusLoading:false,focusError:null,focusSaving:false,saveFocus:vi.fn(),refreshFocus:vi.fn()};
}
describe("condition photo UI",()=>{
  it.each(["normal","true"] as const)("shows the same photo task in %s without a classification form",mode=>{
    session(mode);
    const html=renderToStaticMarkup(createElement(KeyPoints));
    expect(html.match(/data-focus-check="oven:kitchen"/g)).toHaveLength(1);
    expect(html).toContain(translate("en","focus.photoAlways"));
    expect(html).not.toContain(translate("en","focus.savePhotos"));
    expect(html).toContain(translate("en","focus.autoPhotos"));
    expect(html).not.toContain("textarea");
    expect(html).not.toContain("answer-good");
    expect(html).not.toContain("OVEN");
  });
  it("shows that same shared checkpoint in an applicable zone",()=>{
    session("true",true);
    const html=renderToStaticMarkup(createElement(FocusChecks,{zone:"service"}));
    expect(html).toContain('data-focus-check="oven:kitchen"');
    expect(html).toContain(translate("en","focus.recorded"));
    expect(html).toContain("/api/current/photo/owned.jpg");
    expect(html).not.toContain("target=\"_blank\"");
    expect(renderToStaticMarkup(createElement(FocusChecks,{zone:"hall"}))).toBe("");
  });
});
