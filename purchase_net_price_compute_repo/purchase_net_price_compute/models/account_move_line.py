from odoo import api, fields, models
import logging

_logger = logging.getLogger(__name__)

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    net_price = fields.Float(
        string="Net Price (Landed)", 
        readonly=True,
        help="Net landed price from purchase order (includes discount and freight)"
    )
    
    use_custom_pricing = fields.Boolean(
        string='Custom Pricing',
        help="Indicates if this line uses custom vendor pricing"
    )
    
    applied_discount = fields.Float(
        string="Applied Discount %",
        readonly=True
    )
    
    applied_freight = fields.Float(
        string="Applied Freight %",
        readonly=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Override to use net_price when creating bill lines from PO"""
        for vals in vals_list:
            # Check if this is a vendor bill line with purchase_line_id
            if vals.get('purchase_line_id'):
                po_line = self.env['purchase.order.line'].browse(vals['purchase_line_id'])
                
                # If the PO line uses custom pricing, use net_price WITHOUT tax
                if po_line and po_line.use_custom_pricing:
                    _logger.info(f"=== Creating Bill Line with Custom Pricing ===")
                    _logger.info(f"Product: {po_line.product_id.name}")
                    _logger.info(f"PO Unit Price: {po_line.price_unit}")
                    _logger.info(f"Net Price (with tax): {po_line.net_price}")
                    
                    # Calculate net price WITHOUT tax (to avoid double taxation)
                    # Net price already includes tax, so we need to back it out
                    net_price_without_tax = po_line.net_price
                    
                    if po_line.taxes_id:
                        # Get the total tax rate
                        total_tax_rate = sum(tax.amount for tax in po_line.taxes_id if tax.amount_type == 'percent')
                        # Back out the tax to get the base price
                        net_price_without_tax = po_line.net_price / (1 + total_tax_rate / 100)
                    
                    _logger.info(f"Net Price (without tax): {net_price_without_tax}")
                    
                    # Store the net price info
                    vals['net_price'] = po_line.net_price  # Store the full net price for reference
                    vals['use_custom_pricing'] = True
                    vals['applied_discount'] = po_line.applied_discount
                    vals['applied_freight'] = po_line.applied_freight
                    
                    # CRITICAL: Set price_unit to net_price WITHOUT tax
                    # Odoo will add tax on top of this, giving us the correct total
                    vals['price_unit'] = net_price_without_tax
                    
                    _logger.info(f"Bill Line Price Unit set to: {vals['price_unit']}")
                    _logger.info(f"Tax will be applied by Odoo on top")
        
        return super(AccountMoveLine, self).create(vals_list)

    def write(self, vals):
        """Override to maintain net_price when updating bill lines"""
        result = super(AccountMoveLine, self).write(vals)
        
        # If purchase_line_id is being set, update pricing
        if 'purchase_line_id' in vals and vals['purchase_line_id']:
            for line in self:
                po_line = self.env['purchase.order.line'].browse(vals['purchase_line_id'])
                
                if po_line and po_line.use_custom_pricing:
                    line.write({
                        'net_price': po_line.net_price,
                        'use_custom_pricing': True,
                        'applied_discount': po_line.applied_discount,
                        'applied_freight': po_line.applied_freight,
                        'price_unit': po_line.net_price,
                    })
        
        return result