import { CircleAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/dashboard-ui/alert";
import { Button } from "@/dashboard-ui/button";
import { Skeleton } from "@/dashboard-ui/skeleton";

export function LoadingPanel({ message }: { message: string }) {
  return (
    <div role="status">
      <span className="sr-only">{message}</span>
      <Skeleton className="h-60 w-full motion-reduce:animate-none" />
    </div>
  );
}

export function ErrorPanel({ title, message, onRetry }: {
  title: string;
  message: string;
  onRetry: () => void;
}) {
  return (
    <Alert variant="destructive" role="alert">
      <CircleAlert />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription className="flex flex-wrap items-center justify-between gap-3">
        {message}
        <Button variant="outline" size="sm" onClick={onRetry}>Retry</Button>
      </AlertDescription>
    </Alert>
  );
}
