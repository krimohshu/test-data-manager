output "url" {
  value = "https://${azurerm_container_app.tdm.ingress[0].fqdn}"
}

output "acr_name" {
  value = azurerm_container_registry.tdm.name
}

output "resource_group" {
  value = azurerm_resource_group.tdm.name
}

output "container_app" {
  value = azurerm_container_app.tdm.name
}
