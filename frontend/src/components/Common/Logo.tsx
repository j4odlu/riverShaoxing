import { Link } from "@tanstack/react-router"
export function Logo({
  asLink = true,
}: {
  variant?: string
  className?: string
  asLink?: boolean
}) {
  const content = <span className="font-semibold text-lg">企业经营管理</span>
  return asLink ? <Link to="/">{content}</Link> : content
}
