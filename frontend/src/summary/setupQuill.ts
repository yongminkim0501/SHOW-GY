import Quill from "quill";
import ImageResize from "@mgreminger/quill-image-resize-module";
import { Mention } from "quill-mention";
import { SgMathBlockBlot } from "./mathBlot";
import { SgDividerBlot } from "./dividerBlot";

const Q: any = (Quill as any).default ?? Quill;
(window as any).Quill = Q;

const Size: any = Q.import("formats/size");
Size.whitelist = ["small", false, "large", "huge"];
Q.register(Size, true);

const { StyleAttributor, Scope } = Q.import("parchment");
Q.register(new StyleAttributor("lineHeight", "line-height", {
  scope: Scope.BLOCK,
  whitelist: ["1", "1.2", "1.4", "1.6", "1.7", "1.8", "2"],
}), true);

const Font: any = Q.import("formats/font");
Font.whitelist = [
  "sans-serif",
  "serif",
  "monospace",
  "YeogiOttaeJalnan",
  "OngleipParkDahyeon",
  "KerisKeduLine",
  "Yeongwol",
  "Hamchorom",
  "Simple",
  "DaeguDongseongRo",
  "GiantsInline",
  "Mujeokhaebeong",
  "Cafe24Decobox",
  "NanumGothic",
  "NanumMyeongjo",
  "JejuGothic",
  "BlackHanSans",
];

Q.register(Font, true);
Q.register("modules/imageResize", ImageResize);
Q.register("modules/mention", Mention);
Q.register(SgMathBlockBlot, true);
Q.register(SgDividerBlot, true);

export { Q };
