/** A remembered local identity is a data scope, never server authorization. */
import { z } from "zod";
import { prepared, preparedAccess, type PreparedIdentity, type PreparedContract } from "./offline";
import { miniActorId } from "../shared/miniHost";
import { SHELL_PROTOCOL } from "./preparedContract";
const KEY="decimus-prepared-active-scope-v1";
const identitySchema=z.object({actorId:z.string().min(1),tenantId:z.string().min(1)});
export function activePreparedIdentity():PreparedIdentity|null {
  try {
    const identity=identitySchema.parse(JSON.parse(localStorage.getItem(KEY)??"null"));
    const actor=miniActorId();return actor&&actor!==identity.actorId?null:identity;
  }catch{return null;}
}
export function rememberPreparedIdentity(identity:PreparedIdentity):void {
  const actor=miniActorId();if(actor&&actor!==identity.actorId)throw new Error("identity");
  localStorage.setItem(KEY,JSON.stringify(identity));
}
export function forgetPreparedIdentity():void {localStorage.removeItem(KEY);}
export const preparedContract=(edition:string):PreparedContract=>({...SHELL_PROTOCOL,catalogue:edition,rules:edition});
export async function preparedSession(id:string) {
  const identity=activePreparedIdentity();if(!identity)throw new Error("identity");
  const value=await prepared(id,undefined,identity);if(!value)throw new Error("locked");
  const reason=preparedAccess(value,identity,preparedContract(value.capture.checklist_version));
  if(reason!=="ready")throw new Error(reason);
  return value;
}
