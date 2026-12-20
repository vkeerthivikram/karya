import { createElement } from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";

// Model output is untrusted. Only the app's verified task buttons navigate.
export default function AssistantAnswer({ answer }: { answer: string }) {
  return createElement(Markdown, {
    children: answer,
    remarkPlugins: [gfm],
    skipHtml: true,
    disallowedElements: ["a", "img", "input"],
    unwrapDisallowed: true,
  });
}
