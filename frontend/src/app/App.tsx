import { BrowserRouter } from "react-router-dom";
import { ActorProvider } from "./providers/ActorProvider";
import { QueryProvider } from "./providers/QueryProvider";
import { AppRoutes } from "./router/routes";

export function App() {
  return (
    <QueryProvider>
      <ActorProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </ActorProvider>
    </QueryProvider>
  );
}
