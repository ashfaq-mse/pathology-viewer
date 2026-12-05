import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pathology Viewer",
  description: "DICOM whole-slide image viewer with annotations, streaming from S3",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
