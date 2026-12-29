import "./style.css";
export const metadata = { title: "QA Sentinel · Mission Control" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
