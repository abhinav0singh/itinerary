import type { Metadata } from "next";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DeveloperApi } from "@/components/business/developer-api";
import { VendorConcept } from "@/components/business/vendor-concept";

export const metadata: Metadata = { title: "For Business" };

/** The vendor concept is feature-flagged: set NEXT_PUBLIC_FEATURE_VENDOR_DEMO=off to hide it. */
const VENDOR_DEMO = process.env.NEXT_PUBLIC_FEATURE_VENDOR_DEMO !== "off";

export default function BusinessPage() {
  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-8 p-4 lg:p-6">
      <header>
        <h1 className="font-display text-3xl font-semibold tracking-tight">For Business</h1>
        <p className="mt-2 max-w-2xl text-winter/80">
          The same connection signal could help people who meet trains: station food vendors, pickup drivers and travel apps. This page shows the idea and the API. It has not been validated with any business.
        </p>
      </header>
      <Tabs defaultValue={VENDOR_DEMO ? "vendor" : "api"}>
        <TabsList>
          {VENDOR_DEMO && <TabsTrigger value="vendor">Vendor concept</TabsTrigger>}
          <TabsTrigger value="api">Developer API</TabsTrigger>
        </TabsList>
        {VENDOR_DEMO && (
          <TabsContent value="vendor" className="mt-6">
            <VendorConcept />
          </TabsContent>
        )}
        <TabsContent value="api" className="mt-6">
          <DeveloperApi />
        </TabsContent>
      </Tabs>
    </div>
  );
}
