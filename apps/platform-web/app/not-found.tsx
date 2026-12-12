import { Empty, LinkButton } from "@/components/ui";

export default function NotFound() {
  return (
    <Empty title="Page not found" action={<LinkButton href="/projects" variant="primary">Go to projects</LinkButton>}>
      There is nothing at this address.
    </Empty>
  );
}
