import { useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { createAddress, listAddresses, updateAddress } from "@/lib/api/checkout";
import { getErrorMessage } from "@/lib/api/client";
import type { DeliveryAddress } from "@/types/api";
import { Button, Input, Select } from "@/components/ui/primitives";

const addressSchema = z.object({
  full_name: z.string().min(2, "Full name is required."),
  phone: z.string().min(7, "Phone number is required."),
  address_line_1: z.string().min(3, "Address line 1 is required."),
  address_line_2: z.string().optional(),
  city: z.string().min(2, "City is required."),
  state: z.string().min(2, "State is required."),
  postal_code: z.string().min(3, "Postal code is required."),
  country: z.string().length(2, "Use a 2-letter country code."),
  is_default: z.boolean(),
});

type AddressFormValues = z.infer<typeof addressSchema>;

interface AddressFormProps {
  onContinue: (address: DeliveryAddress) => void;
  loading?: boolean;
}

export function AddressForm({ onContinue, loading }: AddressFormProps) {
  const [addresses, setAddresses] = useState<DeliveryAddress[]>([]);
  const [selectedId, setSelectedId] = useState<string>("new");
  const [fetching, setFetching] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const form = useForm<AddressFormValues>({
    resolver: zodResolver(addressSchema),
    mode: "onChange",
    defaultValues: {
      full_name: "",
      phone: "",
      address_line_1: "",
      address_line_2: "",
      city: "",
      state: "",
      postal_code: "",
      country: "PK",
      is_default: true,
    },
  });

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const items = await listAddresses();
        if (!active) return;
        setAddresses(items);
        const defaultAddress = items.find((item) => item.is_default) ?? items[0];
        if (defaultAddress) {
          setSelectedId(defaultAddress.id);
          form.reset({
            full_name: defaultAddress.full_name,
            phone: defaultAddress.phone,
            address_line_1: defaultAddress.address_line_1,
            address_line_2: defaultAddress.address_line_2 ?? "",
            city: defaultAddress.city,
            state: defaultAddress.state,
            postal_code: defaultAddress.postal_code,
            country: defaultAddress.country,
            is_default: defaultAddress.is_default,
          });
        }
      } catch (fetchError) {
        if (active) setError(getErrorMessage(fetchError, "Unable to load saved addresses."));
      } finally {
        if (active) setFetching(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [form]);

  function applyAddress(address: DeliveryAddress) {
    setSelectedId(address.id);
    form.reset({
      full_name: address.full_name,
      phone: address.phone,
      address_line_1: address.address_line_1,
      address_line_2: address.address_line_2 ?? "",
      city: address.city,
      state: address.state,
      postal_code: address.postal_code,
      country: address.country,
      is_default: address.is_default,
    });
  }

  const onSubmit = form.handleSubmit(async (values: AddressFormValues) => {
    setSaving(true);
    setError(null);
    try {
      const payload = {
        full_name: values.full_name,
        phone: values.phone,
        address_line_1: values.address_line_1,
        address_line_2: values.address_line_2?.trim() ? values.address_line_2.trim() : null,
        city: values.city,
        state: values.state,
        postal_code: values.postal_code,
        country: values.country,
        is_default: values.is_default,
      };
      const saved =
        selectedId === "new"
          ? await createAddress(payload)
          : await updateAddress(selectedId, payload);
      onContinue(saved);
    } catch (submitError) {
      setError(getErrorMessage(submitError, "Unable to save address."));
    } finally {
      setSaving(false);
    }
  });

  const isValid = form.formState.isValid;

  return (
    <div className="space-y-6">
      {addresses.length > 0 ? (
        <div className="space-y-3">
          <p className="text-sm font-medium text-text-primary">Saved addresses</p>
          <div className="grid gap-3 md:grid-cols-2">
            {addresses.map((address) => (
              <button
                key={address.id}
                type="button"
                onClick={() => applyAddress(address)}
                className={`rounded-lg border p-4 text-left transition ${
                  selectedId === address.id ? "border-accent bg-accent/5" : "border-border bg-surface"
                }`}
              >
                <p className="font-medium text-text-primary">{address.full_name}</p>
                <p className="mt-1 text-sm text-text-muted">
                  {address.address_line_1}, {address.city}
                </p>
              </button>
            ))}
            <button
              type="button"
              onClick={() => {
                setSelectedId("new");
                form.reset({
                  full_name: "",
                  phone: "",
                  address_line_1: "",
                  address_line_2: "",
                  city: "",
                  state: "",
                  postal_code: "",
                  country: "PK",
                  is_default: addresses.length === 0,
                });
              }}
              className={`rounded-lg border border-dashed p-4 text-left ${
                selectedId === "new" ? "border-accent bg-accent/5" : "border-border"
              }`}
            >
              <p className="font-medium text-text-primary">Add new address</p>
            </button>
          </div>
        </div>
      ) : null}

      <form className="grid gap-4" onSubmit={onSubmit}>
        <div className="grid gap-4 md:grid-cols-2">
          <Input label="Full name" error={form.formState.errors.full_name?.message} {...form.register("full_name")} />
          <Input label="Phone" error={form.formState.errors.phone?.message} {...form.register("phone")} />
        </div>
        <Input label="Address line 1" error={form.formState.errors.address_line_1?.message} {...form.register("address_line_1")} />
        <Input label="Address line 2 (optional)" error={form.formState.errors.address_line_2?.message} {...form.register("address_line_2")} />
        <div className="grid gap-4 md:grid-cols-3">
          <Input label="City" error={form.formState.errors.city?.message} {...form.register("city")} />
          <Input label="State" error={form.formState.errors.state?.message} {...form.register("state")} />
          <Input label="Postal code" error={form.formState.errors.postal_code?.message} {...form.register("postal_code")} />
        </div>
        <Select label="Country" error={form.formState.errors.country?.message} {...form.register("country")}>
          <option value="PK">Pakistan</option>
          <option value="IN">India</option>
        </Select>
        {error ? <p className="text-sm text-red-400">{error}</p> : null}
        <Button type="submit" loading={saving || loading || fetching} disabled={!isValid || fetching}>
          Continue to summary
        </Button>
      </form>
    </div>
  );
}
