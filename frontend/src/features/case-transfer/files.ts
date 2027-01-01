import type { ChosenFile } from "./api";

/** The same as MAX_IMPORT_BYTES in the backend, which has the last word. */
const MAX_MB = 5;

/** What is wrong with a file, before it is sent. */
export class FileProblem extends Error {}

const tooLarge = () =>
  new FileProblem(`This file is larger than ${MAX_MB} MB. Split it into smaller files.`);

const isTooLarge = (bytes: number) => bytes > MAX_MB * 1024 * 1024;

/** Text in UTF-8, or else in Windows-1252, as older versions of Excel save it. */
export function decode(bytes: ArrayBuffer): string {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder("windows-1252").decode(bytes);
  }
}

export async function readFile(file: File): Promise<ChosenFile> {
  if (isTooLarge(file.size)) throw tooLarge();
  let bytes: ArrayBuffer;
  try {
    bytes = await file.arrayBuffer();
  } catch {
    throw new FileProblem("This file cannot be opened. Choose it again.");
  }
  const content = decode(bytes);
  // It is sent as UTF-8, where an accent takes more room than in Windows-1252.
  if (isTooLarge(new Blob([content]).size)) throw tooLarge();
  return {
    file_name: file.name.slice(-255),
    format: /\.json$/i.test(file.name) ? "json" : "csv",
    content,
  };
}

export function saveFile(name: string, content: Blob) {
  const url = URL.createObjectURL(content);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  // Some browsers start the download a moment later.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

const SAMPLE = `key,title,preconditions,priority,kind,status,tags,step,action,data,expected
DEMO-1,Pay with a saved card,The customer has a saved card.,high,manual,active,"checkout, smoke",1,Open the cart,,The total is shown
DEMO-1,,,,,,,2,Choose the saved card,Visa ending in 4242,The last four digits are shown
DEMO-1,,,,,,,3,Confirm the payment,,The order confirmation opens
DEMO-2,Sign out,,medium,manual,draft,account,1,Select Sign out,,The start page opens
`;

export const saveSample = () =>
  // The mark in front tells Excel that it is UTF-8.
  saveFile("sample-test-cases.csv", new Blob(["\ufeff", SAMPLE], { type: "text/csv" }));
