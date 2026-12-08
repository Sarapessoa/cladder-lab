// Anotações compartilhadas da etapa 4, guardadas no Vercel Blob.
// Cada versão de uma anotação é um blob imutável v1/<caso>/<revisor>/<carimbo>.json;
// ao salvar, as versões anteriores do mesmo par caso/revisor são apagadas.
import { timingSafeEqual } from "node:crypto";
import { del, list, put } from "@vercel/blob";

const PREFIX = "v1/";
const STEPS = new Set(["graph", "query_type", "formalization", "data", "estimand", "arithmetic", "final_decision", "gold_or_question"]);
const HYPOTHESES = new Set(["H1", "H2", "H3"]);
const STATUSES = new Set(["draft", "reviewed"]);
const CASE_ID = /^(teacher|unfiltered|unfiltered2)\/\d{1,7}$/;
const LIST_TTL_MS = 8000;

const contents = new Map(); // url -> anotação (os blobs são imutáveis)
let listing = { at: 0, blobs: null };

export function slug(text) {
  return String(text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
}

function authorized(req) {
  const expected = process.env.ANNOTATION_CODE;
  if (!expected) return true;
  const given = Buffer.from(String(req.headers["x-annotation-code"] || ""));
  const wanted = Buffer.from(expected);
  return given.length === wanted.length && timingSafeEqual(given, wanted);
}

async function listAll() {
  if (listing.blobs && Date.now() - listing.at < LIST_TTL_MS) return listing.blobs;
  const blobs = [];
  let cursor;
  do {
    const page = await list({ prefix: PREFIX, cursor, limit: 1000 });
    blobs.push(...page.blobs);
    cursor = page.hasMore ? page.cursor : undefined;
  } while (cursor);
  listing = { at: Date.now(), blobs };
  return blobs;
}

async function readAll() {
  const latest = new Map();
  for (const blob of await listAll()) {
    const parts = blob.pathname.slice(PREFIX.length).split("/");
    if (parts.length !== 3) continue;
    const key = `${parts[0]}/${parts[1]}`;
    if (!latest.has(key) || latest.get(key).pathname < blob.pathname) latest.set(key, blob);
  }
  const rows = await Promise.all([...latest.values()].map(async (blob) => {
    if (!contents.has(blob.url)) {
      const response = await fetch(blob.url);
      if (!response.ok) return null;
      contents.set(blob.url, await response.json());
    }
    return contents.get(blob.url);
  }));
  return rows.filter(Boolean);
}

function validate(body) {
  const a = body && typeof body === "object" ? body : {};
  const errors = [];
  if (!CASE_ID.test(a.case_id || "")) errors.push("case_id inválido");
  const reviewer = String(a.reviewer || "").trim().slice(0, 60);
  if (!slug(reviewer)) errors.push("revisor(a) sem nome");
  if (!STATUSES.has(a.review_status)) errors.push("review_status inválido");
  if (a.first_error_step != null && !STEPS.has(a.first_error_step)) errors.push("etapa inválida");
  if (a.review_status === "reviewed" && !a.first_error_step) errors.push("revisão sem etapa");
  const tags = Array.isArray(a.hypothesis_tags) ? [...new Set(a.hypothesis_tags)] : [];
  if (!tags.every((t) => HYPOTHESES.has(t))) errors.push("hipótese inválida");
  const notes = a.notes == null ? null : String(a.notes).slice(0, 4000);
  return {
    errors,
    entry: {
      case_id: a.case_id, reviewer, reviewer_slug: slug(reviewer), review_status: a.review_status,
      first_error_step: a.first_error_step || null, hypothesis_tags: tags.sort(), notes: notes && notes.trim() ? notes.trim() : null,
      reviewed_at: typeof a.reviewed_at === "string" ? a.reviewed_at.slice(0, 40) : null, saved_at: new Date().toISOString(),
    },
  };
}

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  if (!authorized(req)) return res.status(401).json({ error: "código de acesso inválido" });
  try {
    if (req.method === "GET") return res.status(200).json({ annotations: await readAll(), server_time: new Date().toISOString() });
    if (req.method !== "POST") return res.status(405).json({ error: "método não suportado" });
    const { errors, entry } = validate(typeof req.body === "string" ? JSON.parse(req.body) : req.body);
    if (errors.length) return res.status(400).json({ error: errors.join("; ") });
    const folder = `${PREFIX}${entry.case_id.replace("/", "-")}/${entry.reviewer_slug}/`;
    const saved = await put(`${folder}${String(Date.now()).padStart(15, "0")}.json`, JSON.stringify(entry), {
      access: "public", addRandomSuffix: false, contentType: "application/json", cacheControlMaxAge: 31536000,
    });
    contents.set(saved.url, entry);
    const older = (await list({ prefix: folder })).blobs.filter((b) => b.pathname < saved.pathname).map((b) => b.url);
    if (older.length) await del(older);
    listing = { at: 0, blobs: null };
    return res.status(200).json({ annotation: entry });
  } catch (error) {
    console.error(error);
    return res.status(500).json({ error: "falha no armazenamento" });
  }
}
