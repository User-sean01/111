import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks'; 
import { InlineMath, BlockMath } from 'react-katex';

interface RichTextViewProps {
  text: string;
}

const RichTextView: React.FC<RichTextViewProps> = ({ text }) => {
  // Regex to find and capture both inline ($...$) and block ($$...$$) LaTeX expressions
  const latexRegex = /(\$\$[\s\S]*?\$\$|\$[\s\S]*?\$)/g;
  const parts = text.split(latexRegex);

  return (
    <div className="prose prose-sm max-w-none">
      {parts.map((part, index) => {
        if (part.startsWith('$$') && part.endsWith('$$')) {
          // Render block math, removing the '$$' delimiters
          return <BlockMath key={index}>{part.slice(2, -2)}</BlockMath>;
        } else if (part.startsWith('$') && part.endsWith('$')) {
          // Render inline math, removing the '$' delimiters
          return <InlineMath key={index}>{part.slice(1, -1)}</InlineMath>;
        } else {
          // Render the rest as Markdown
          return <ReactMarkdown key={index} remarkPlugins={[remarkGfm, remarkBreaks]}>{part}</ReactMarkdown>;
        }
      })}
    </div>
  );
};

export default RichTextView;