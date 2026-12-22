import Link from "next/link";
import { Card } from "@/components/Card";

export default function NotFound() {
  return (
    <Card title="Page not found">
      <p className="text-muted">
        That page does not exist. <Link className="text-accent underline" href="/">Return to the plant overview</Link>.
      </p>
    </Card>
  );
}
