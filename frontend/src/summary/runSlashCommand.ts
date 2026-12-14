import type Quill from "quill";
import type { SlashItemId } from "./slashItems";


{/*슬래시 명령어 실행하는 로직 */ }
export type SlashCommandHelpers = {
  pickImageFile: () => Promise<File | null>;
  readAsDataURL: (file: File) => Promise<string>;
  insert3x3Table: (q: Quill) => void;
};

{/*슬래시 명령어 실행하는 로직 */ }
export async function runSlashCommand(
  q: Quill,
  cmd: SlashItemId | string,
  helpers: SlashCommandHelpers,
  fromToolbar = false,
) {
  // 표, 코드블록, 텍스트블록 안에서는 명령어 실행 불가
  const range = q.getSelection(true);
  if (!range) return;
  // Check the current line only. The previous character may belong to a table.
  const formats = q.getFormat(range.index, 0);
  if (formats.table || formats.blockquote || formats['code-block']) return;

  if (!fromToolbar) {
    const before = q.getText(Math.max(0, range.index - 50), Math.min(range.index, 50));
    const command = before.match(/\/[a-z]*$/i)?.[0];
    if (command) q.deleteText(range.index - command.length, command.length, "user");
  }

  const insertAt = q.getSelection(true)?.index ?? range.index;

  if (cmd === "text") {
    q.insertText(insertAt, "\n", "user");
    q.formatLine(insertAt, 1, "blockquote", true, "user");
    q.setSelection(insertAt + 1, 0, "silent");
    return;
  }

  if (cmd === "code") {
    q.insertText(insertAt, "\n", "user");
    q.formatLine(insertAt + 1, 1, "code-block", "plain", "user");
    q.setSelection(insertAt + 1, 0, "silent");
    return;
  }

  if (cmd === "image") {
    const file = await helpers.pickImageFile();
    if (!file) return;
    const url = await helpers.readAsDataURL(file);
    q.insertEmbed(insertAt, "image", url, "user");
    q.insertText(insertAt + 1, "\n", "user");
    q.setSelection(insertAt + 2, 0, "silent");
    return;
  }

  if (cmd === "math") {
    const existing = new Set(q.root.querySelectorAll(".sg-math-block"));
    q.insertEmbed(insertAt, "sg-math-block", { tex: "" }, "user");
    q.insertText(insertAt + 1, "\n", "user");
    q.setSelection(insertAt + 2, 0, "silent");

    requestAnimationFrame(() => {
      const root = q.root as HTMLElement;
      const nodes = root.querySelectorAll(".sg-math-block");
      const last = Array.from(nodes).find(node => !existing.has(node)) as HTMLElement | undefined;
      if (!last) return;
      last.scrollIntoView({ block: "nearest" });
      last.click();
    });

    return;
  }

  if (cmd === "table") {
    helpers.insert3x3Table(q);
  }
}
