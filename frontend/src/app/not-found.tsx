import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-xl space-y-4 px-4 py-16 text-center">
      <h1 className="text-2xl font-bold">पान सापडले नाही · पेज नहीं मिला · Page not found</h1>
      <Link href="/" className="btn-primary">मुख्यपृष्ठ · Home</Link>
    </main>
  );
}
