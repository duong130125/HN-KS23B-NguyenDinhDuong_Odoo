from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from datetime import datetime, timedelta

class HotelBooking(models.Model):
    _name = 'hotel.booking'
    _description = 'Phiếu đặt phòng'
    _rec_name = 'code'
    _order = 'check_in desc'
    
    code = fields.Char(string='Mã booking', required=True, readonly=True, copy=False, default='/')
    check_in = fields.Date(string='Ngày nhận phòng', required=True, default=fields.Date.today())
    check_out = fields.Date(string='Ngày trả phòng', required=True)
    duration = fields.Integer(string='Số đêm lưu trú', compute='_compute_duration', store=True)
    total_amount = fields.Integer(string='Tổng thành tiền', compute='_compute_total_amount', store=True)
    state = fields.Selection([
        ('draft', 'Nháp'),
        ('confirmed', 'Đã xác nhận'),
        ('done', 'Hoàn thành')
    ], string='Trạng thái', default='draft', required=True)
    
    # Relationships
    customer_id = fields.Many2one('hotel.customer', string='Khách hàng', required=True)
    room_id = fields.Many2one('hotel.room', string='Phòng', required=True)
    service_ids = fields.Many2many('hotel.service', string='Dịch vụ')
    
    # Computed fields
    room_price_per_night = fields.Integer(string='Giá phòng/đêm', related='room_id.price_per_night', store=True)
    room_status = fields.Selection(string='Trạng thái phòng', related='room_id.status', store=True)
    service_total = fields.Integer(string='Tổng tiền dịch vụ', compute='_compute_service_total')
    
    @api.depends('check_in', 'check_out')
    def _compute_duration(self):
        for booking in self:
            if booking.check_in and booking.check_out:
                check_in = fields.Date.from_string(booking.check_in)
                check_out = fields.Date.from_string(booking.check_out)
                if check_out > check_in:
                    booking.duration = (check_out - check_in).days
                else:
                    booking.duration = 0
            else:
                booking.duration = 0
    
    @api.depends('service_ids')
    def _compute_service_total(self):
        for booking in self:
            booking.service_total = sum(service.price for service in booking.service_ids)
    
    @api.depends('duration', 'room_price_per_night', 'service_total')
    def _compute_total_amount(self):
        for booking in self:
            room_amount = booking.duration * booking.room_price_per_night if booking.duration else 0
            booking.total_amount = room_amount + booking.service_total
    
    @api.onchange('check_in')
    def _onchange_check_in(self):
        if self.check_in:
            check_in_date = fields.Date.from_string(self.check_in)
            next_day = check_in_date + timedelta(days=1)
            self.check_out = fields.Date.to_string(next_day)
    
    @api.onchange('room_id')
    def _onchange_room_id(self):
        if self.room_id and self.room_id.status == 'maintenance':
            return {
                'warning': {
                    'title': 'Cảnh báo',
                    'message': 'Phòng này đang bảo trì, vui lòng chọn phòng khác!'
                }
            }
    
    @api.constrains('check_in', 'check_out')
    def _check_dates(self):
        for booking in self:
            if booking.check_in and booking.check_out:
                if booking.check_out <= booking.check_in:
                    raise ValidationError(_('Ngày trả phòng không hợp lệ!'))
    
    @api.constrains('room_id')
    def _check_room_status(self):
        for booking in self:
            if booking.room_id and booking.room_id.status == 'occupied':
                raise ValidationError(_('Phòng này đang có khách ở!'))
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('code') or vals.get('code') == '/':
                vals['code'] = self.env['ir.sequence'].next_by_code('hotel.booking') or 'SEQUENCE-NOT-FOUND'
            if 'room_id' in vals:
                room = self.env['hotel.room'].browse(vals['room_id'])
                if room.status == 'occupied':
                    raise ValidationError(_('Phòng này đang có khách ở!'))
        return super(HotelBooking, self).create(vals_list)
    
    def write(self, vals):
        if 'room_id' in vals:
            room = self.env['hotel.room'].browse(vals['room_id'])
            if room.status == 'occupied':
                raise ValidationError(_('Phòng này đang có khách ở!'))
        return super(HotelBooking, self).write(vals)
    

    def action_confirm(self):
        for booking in self:
            if booking.state == 'draft':
                # Cập nhật trạng thái phòng
                booking.room_id.status = 'occupied'
                booking.state = 'confirmed'
    
    def action_done(self):
        for booking in self:
            if booking.state == 'confirmed':
                # Cập nhật trạng thái phòng
                booking.room_id.status = 'available'
                booking.state = 'done'
    
    def action_draft(self):
        for booking in self:
            if booking.state in ['confirmed', 'done']:
                # Cập nhật trạng thái phòng
                booking.room_id.status = 'available'
                booking.state = 'draft'
    
    def unlink(self):
        for booking in self:
            if booking.state not in ['draft']:
                raise UserError(_('Không thể xóa booking đã xác nhận hoặc hoàn thành!'))
            # Cập nhật trạng thái phòng nếu cần
            if booking.room_id.status == 'occupied' and booking.state == 'confirmed':
                booking.room_id.status = 'available'
        return super(HotelBooking, self).unlink()