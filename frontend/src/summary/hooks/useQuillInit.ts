import { useEffect } from "react";
import type { RefObject, MutableRefObject, Dispatch, SetStateAction } from "react";
import type Quill from "quill";
import QuillMarkdown from "quilljs-markdown";
import { Q } from "../setupQuill";
import { SLASH_ITEMS } from "../slashItems";
import { runSlashCommand } from "../runSlashCommand";
import { attachTableInteractions } from "../table/tableAttach";
import { isCursorInTable, isCursorInCodeBlock, isCursorInTextBlock } from "../table/tableHelpers";
import { detectAndConvertTableSyntax, detectAndConvertMathSyntax } from "../table/parseTableSyntax";

type TableModule = {
  insertTable: (rows: number, cols: number) => void;
};

type UseQuillInitArgs = {
  editorRef: RefObject<HTMLDivElement>;
  quillRef: MutableRefObject<Quill | null>;
  insertRef: MutableRefObject<((command: "table" | "math") => void) | null>;
  setTablePlus: Dispatch<SetStateAction<any>>;
  hoveredTableRef: MutableRefObject<HTMLTableElement | null>;
  tableApiRef: MutableRefObject<{
    addRow?: (where: "above" | "below") => void;
    addCol?: (where: "left" | "right") => void;
    refresh?: () => void;
  }>;
  mathOpenRef: MutableRefObject<boolean>;
  mathTargetElRef: MutableRefObject<HTMLElement | null>;
  mathPrevTexRef: MutableRefObject<string>;
  mathInputRef: MutableRefObject<HTMLTextAreaElement | null>;
  setMathTex: Dispatch<SetStateAction<string>>;
  setMathPos: Dispatch<SetStateAction<{ top: number; left: number }>>;
  setMathOpen: Dispatch<SetStateAction<boolean>>;
};

export function useQuillInit({
  editorRef,
  quillRef,
  insertRef,
  setTablePlus,
  hoveredTableRef,
  tableApiRef,
  mathOpenRef,
  mathTargetElRef,
  mathPrevTexRef,
  mathInputRef,
  setMathTex,
  setMathPos,
  setMathOpen,
}: UseQuillInitArgs) {
  useEffect(() => {
    const el = editorRef.current;
    if (!el || quillRef.current) return;

    {/*이미지 생성*/}
    const pickImageFile = (): Promise<File | null> =>
      new Promise((resolve) => {
        const input = document.createElement("input");
        input.type = "file";
        input.accept = "image/*";
        input.onchange = () => resolve(input.files?.[0] ?? null);
        input.click();
      });
    
    {/*base64로 변환*/}
    const readAsDataURL = (file: File): Promise<string> =>
      new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
    
    {/*표 삽입 로직*/}
    const insert3x3Table = (q: Quill) => {
      const tb = q.getModule("table") as TableModule | null;
      if (!tb) return;
      tb.insertTable(3, 3);

    };

    let quill: any;
    try {
      quill = new Q(el, {
        theme: "snow",
        modules: {
          table: true,
          toolbar: false,
          imageResize: {},
          history: {
            delay: 1000,
            maxStack: 200,
            userOnly: true,
          },
          keyboard: {
            bindings: {},
          },
          mention: {
            mentionDenotationChars: ["/"],
            showDenotationChar: true,
            minChars: 0,
            allowedChars: /^[A-Za-z]*$/,
            positioningStrategy: "fixed",

            source: (searchTerm: string, renderList: any) => {
              // 표, 코드블록, 텍스트블록 안에서는 드롭다운 미표시
              if (isCursorInTable(quill) || isCursorInCodeBlock(quill) || isCursorInTextBlock(quill)) {
                renderList([], searchTerm);
                return;
              }

              const term = (searchTerm || "").toLowerCase();
              const list = SLASH_ITEMS
                .filter((it) => it.id.startsWith(term) || it.value.includes(searchTerm))
                .map((it) => ({
                  id: it.id,
                  value: it.value,
                  denotationChar: "/",
                  desc: it.desc,
                }));
              renderList(list, searchTerm);
            },

            renderItem: (item: any) => {
              const div = document.createElement("div");
              div.className = "sg-slash-item";
              div.innerHTML = `\n                <div class="sg-slash-title">${item.value}</div>\n              `;
              return div;
            },

            onSelect: (item: any) => {
              requestAnimationFrame(() =>
                runSlashCommand(quill, item.id, {
                  pickImageFile,
                  readAsDataURL,
                  insert3x3Table,
                })
              );
            },
          },
        },
        formats: [
          "size",
          "font",
          "bold",
          "italic",
          "underline",
          "color",
          "align",
          "lineHeight",
          "header",
          "list",
          "blockquote",
          "code-block",
          "image",
          "sg-math-block",
          "table",
        ],
        placeholder: "내용을 입력하거나 / 로 표와 수식을 추가하세요.",
      } as any);
    } catch (err) {
      return;
    }

    {/* '/'를 했을때 드롭다운 나오게 하는 로직 */}
    quill.keyboard.addBinding({ key: 13 }, () => {
      const range = quill.getSelection(true);
      if (!range) return true;

      const before = quill.getText(Math.max(0, range.index - 50), Math.min(50, range.index));
      const m = before.match(/\/(math|code|text|image|table)$/i);
      if (!m) return true;

      const cmd = m[1].toLowerCase();
      void runSlashCommand(quill, cmd, {
        pickImageFile,
        readAsDataURL,
        insert3x3Table,
      });
      return false;
    });

    new QuillMarkdown(quill, {});

    quill.root.style.paddingTop = "8px";

    quillRef.current = quill;
    insertRef.current = command => {
      void runSlashCommand(quill, command, { pickImageFile, readAsDataURL, insert3x3Table }, true);
    };
    
    {/*quill에서 표 관련 인터랙션 붙이는 로직*/}
    const detachTable = attachTableInteractions({
      quill,
      hoveredTableRef,
      setTablePlus,
      tableApiRef,
      mathOpenRef,
    });

    {/*수식 입력 인터랙션 붙이는 로직*/}
    const onRootClick = (e: MouseEvent) => {
      const t = (e.target as HTMLElement | null)?.closest?.(".sg-math-block") as HTMLElement | null;
      if (!t) return;

      const r = t.getBoundingClientRect();

      const tex = t.getAttribute("data-tex") || "";
      mathTargetElRef.current = t;
      mathPrevTexRef.current = tex;

      setMathTex(tex);
      setMathPos({
        top: r.bottom + 10,
        left: r.left,
      });
      setMathOpen(true);
      mathOpenRef.current = true;

      requestAnimationFrame(() => {
        mathInputRef.current?.focus();
        mathInputRef.current?.setSelectionRange(tex.length, tex.length);
      });
    };

    {/* quill에서 포커스 변경, 텍스트 변경 감지하는 로직 */}
    quill.root.addEventListener("click", onRootClick);
    
    quill.root.setAttribute("aria-label", "문서 본문");
    quill.root.setAttribute("role", "textbox");
    quill.root.setAttribute("aria-multiline", "true");
    quill.on("text-change", (_delta: unknown, _old: unknown, source: string) => {
      if (source === "user") {
        detectAndConvertTableSyntax(quill);
        detectAndConvertMathSyntax(quill);
      }
    });

    return () => {
      detachTable();
      quill.root.removeEventListener("click", onRootClick);
      insertRef.current = null;
      quillRef.current = null;
    };
  }, []);
}
