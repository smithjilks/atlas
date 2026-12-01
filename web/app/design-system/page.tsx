import type { Metadata } from "next"
import { ArrowUp, Eye, MoreVertical, Search } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Separator } from "@/components/ui/separator"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"

export const metadata: Metadata = { title: "Design system · Atlas" }

const swatches = [
  {
    name: "Primary",
    hint: "Ocean Green · CTAs, active states",
    className: "bg-primary text-primary-foreground",
  },
  {
    name: "Brand",
    hint: "Cyprus · headings, dark CTAs",
    className: "bg-brand text-brand-foreground",
  },
  {
    name: "Secondary",
    hint: "Aqua Spring · subtle surfaces",
    className: "bg-secondary text-secondary-foreground",
  },
  {
    name: "Info",
    hint: "Indigo · links",
    className: "bg-info text-info-foreground",
  },
  {
    name: "Success",
    hint: "Valid fields, success",
    className: "bg-success text-success-foreground",
  },
  {
    name: "Pending",
    hint: "Pending states",
    className: "bg-pending text-brand",
  },
  {
    name: "Warning",
    hint: "Warnings",
    className: "bg-warning text-warning-foreground",
  },
  {
    name: "Destructive",
    hint: "Errors",
    className: "bg-destructive text-destructive-foreground",
  },
  {
    name: "Muted",
    hint: "Inputs, search fields",
    className: "bg-muted text-muted-foreground border",
  },
]

const typeScale = [
  {
    name: "Display / Header 1",
    spec: "57px · bold",
    className: "text-display font-bold text-heading",
  },
  {
    name: "Header 2",
    spec: "32px · regular",
    className: "text-h2 text-heading",
  },
  {
    name: "Title / Body large",
    spec: "22px · regular",
    className: "text-title text-heading",
  },
  {
    name: "Title for dashboard",
    spec: "18px · bold",
    className: "text-dashboard font-bold text-heading",
  },
  { name: "Body", spec: "16px · 140%", className: "text-base leading-[1.4]" },
  { name: "Small", spec: "14px", className: "text-sm text-muted-foreground" },
]

const orders = [
  {
    id: "#ORD0001",
    product: "Wireless Bluetooth Headphones",
    date: "01-01-2025",
    price: "49.99",
    paid: true,
    status: "Delivered",
  },
  {
    id: "#ORD0002",
    product: "Men's T-Shirt",
    date: "01-01-2025",
    price: "14.99",
    paid: false,
    status: "Pending",
  },
  {
    id: "#ORD0003",
    product: "Coffee Maker",
    date: "01-01-2025",
    price: "79.99",
    paid: false,
    status: "Cancelled",
  },
] as const

const statusVariant = {
  Delivered: "success",
  Pending: "warning",
  Cancelled: "destructive",
} as const

function Section({
  title,
  children,
}: {
  title: string
  children: React.ReactNode
}) {
  return (
    <section className="flex flex-col gap-6">
      <h2 className="text-h2 font-bold text-heading">{title}</h2>
      <Separator />
      {children}
    </section>
  )
}

export default function DesignSystemPage() {
  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-16 px-4 py-12 sm:px-8">
      <header className="flex flex-col gap-2">
        <p className="text-sm text-muted-foreground">Atlas</p>
        <h1 className="text-display font-bold text-heading">Design system</h1>
        <p className="max-w-2xl text-muted-foreground">
          Tokens and components from the dashboard UI kit, built on shadcn/ui.
          Press{" "}
          <kbd className="rounded-sm border px-1 font-mono text-xs">d</kbd> to
          toggle dark mode.
        </p>
      </header>

      <Section title="Colors">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {swatches.map((swatch) => (
            <div key={swatch.name} className="flex items-center gap-4">
              <div
                className={`flex h-20 w-40 shrink-0 items-end rounded-lg p-4 text-xs font-bold tracking-wider uppercase ${swatch.className}`}
              >
                {swatch.name}
              </div>
              <p className="text-sm text-muted-foreground">{swatch.hint}</p>
            </div>
          ))}
        </div>
      </Section>

      <Section title="Typography">
        <div className="flex flex-col divide-y">
          {typeScale.map((type) => (
            <div
              key={type.name}
              className="grid grid-cols-1 gap-2 py-4 sm:grid-cols-[12rem_10rem_1fr] sm:items-baseline"
            >
              <p className="text-sm text-muted-foreground">{type.name}</p>
              <p className="text-sm text-muted-foreground">{type.spec}</p>
              <p className={type.className}>Atlas answers</p>
            </div>
          ))}
        </div>
      </Section>

      <Section title="Buttons">
        <div className="flex flex-wrap items-center gap-4">
          <Button>Add document</Button>
          <Button variant="brand" size="lg">
            Get started
          </Button>
          <Button variant="secondary">Ask Atlas</Button>
          <Button variant="outline">View all</Button>
          <Button variant="ghost">Cancel</Button>
          <Button variant="destructive">Deactivate</Button>
          <Button variant="link">Need help?</Button>
          <Button className="rounded-full">Pill</Button>
          <Button size="icon" variant="outline" aria-label="More actions">
            <MoreVertical />
          </Button>
        </div>
      </Section>

      <Section title="Form fields">
        <div className="grid max-w-3xl grid-cols-1 gap-6 sm:grid-cols-2">
          <div className="flex flex-col gap-3">
            <Label htmlFor="ds-email">E-mail</Label>
            <Input
              id="ds-email"
              type="email"
              placeholder="wade.warren@example.com"
            />
          </div>
          <div className="flex flex-col gap-3">
            <Label htmlFor="ds-password">Current password</Label>
            <div className="relative">
              <Input
                id="ds-password"
                type="password"
                placeholder="Enter password"
                className="pr-10"
              />
              <Eye className="pointer-events-none absolute top-1/2 right-3 size-5 -translate-y-1/2 text-muted-foreground" />
            </div>
          </div>
          <div className="relative sm:col-span-2">
            <Input
              aria-label="Search"
              placeholder="Search data, users, or reports"
              className="rounded-full pr-12 pl-6"
            />
            <Search className="pointer-events-none absolute top-1/2 right-4 size-5 -translate-y-1/2 text-muted-foreground" />
          </div>
        </div>
      </Section>

      <Section title="Badges">
        <div className="flex flex-wrap gap-3">
          <Badge>Indexed</Badge>
          <Badge variant="secondary">Draft</Badge>
          <Badge variant="success">Delivered</Badge>
          <Badge variant="warning">Pending</Badge>
          <Badge variant="destructive">Cancelled</Badge>
          <Badge variant="info">New</Badge>
          <Badge variant="outline">Outline</Badge>
        </div>
      </Section>

      <Section title="Cards">
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          <Card>
            <CardHeader>
              <CardTitle>Total questions</CardTitle>
              <CardDescription>Last 7 days</CardDescription>
              <CardAction>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  aria-label="Card actions"
                >
                  <MoreVertical />
                </Button>
              </CardAction>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex items-end gap-3">
                <span className="text-h2 font-bold text-brand">1,240</span>
                <span className="flex items-center gap-0.5 pb-1 text-sm text-success">
                  <ArrowUp className="size-4" />
                  14.4%
                </span>
              </div>
              <p className="text-sm text-muted-foreground">
                Previous 7 days{" "}
                <span className="font-bold text-info">(1,084)</span>
              </p>
              <Button
                variant="outline"
                size="sm"
                className="self-end rounded-full border-info text-info"
              >
                Details
              </Button>
            </CardContent>
          </Card>
          <Card className="bg-secondary shadow-xl">
            <CardHeader>
              <CardTitle>Selected card</CardTitle>
              <CardDescription>
                8dp Umbra shadow on an Aqua Spring surface.
              </CardDescription>
            </CardHeader>
          </Card>
          <Card className="shadow-none ring-1 ring-border">
            <CardHeader>
              <CardTitle>Normal card</CardTitle>
              <CardDescription>Hairline border, no shadow.</CardDescription>
            </CardHeader>
          </Card>
        </div>
      </Section>

      <Section title="Table">
        <Card className="py-0">
          <Table>
            <TableHeader className="bg-secondary">
              <TableRow>
                <TableHead>Order id</TableHead>
                <TableHead>Product</TableHead>
                <TableHead>Date</TableHead>
                <TableHead className="text-right">Price</TableHead>
                <TableHead>Payment</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {orders.map((order) => (
                <TableRow key={order.id}>
                  <TableCell>{order.id}</TableCell>
                  <TableCell>{order.product}</TableCell>
                  <TableCell>{order.date}</TableCell>
                  <TableCell className="text-right">{order.price}</TableCell>
                  <TableCell>
                    <span className="flex items-center gap-2">
                      <span
                        className={`size-1.5 rounded-full ${order.paid ? "bg-success" : "bg-destructive"}`}
                      />
                      {order.paid ? "Paid" : "Unpaid"}
                    </span>
                  </TableCell>
                  <TableCell>
                    <Badge variant={statusVariant[order.status]}>
                      {order.status}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      </Section>
    </main>
  )
}
