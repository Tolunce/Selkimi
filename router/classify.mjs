import fs from "node:fs";
import {classifyByRules} from "./rules.mjs";
import {estimateTokens} from "./tokens.mjs";
import {DEFAULT_ROUTING_CONFIG} from "./config.mjs";
const prompts=JSON.parse(fs.readFileSync(0,"utf8"));
const result=prompts.map(text=>{
  const {score,tier,confidence,agenticScore}=classifyByRules(text.slice(0,8000),undefined,estimateTokens(text),DEFAULT_ROUTING_CONFIG.scoring);
  return {tier,score,confidence,agenticScore};
});
process.stdout.write(JSON.stringify(result));
